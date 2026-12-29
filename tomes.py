"""What the dump leaves out of each tome, and which tomes an Ascension needs, for the tome pages of an aow4db-style website,
read from the live game with a mod on top if one is given.

    python tomes.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/TomeExtras.json:

    tomes       {tome id: {...}}, the dump's tomes (Data/EN/Tomes.json, a TGridSkillGroup by its resid), each with what it
                has of:
        casting_points  {"tactical": n, "strategic": n}: the Combat and World Map Casting Points researching it gives: the
                        Tokens of the TSideTokenGiverProperty its Initial Side Properties hold ("Tome Tier 1 - Casting
                        Points Unlock"), by the token's name (Tactical Casting Points Token, Strategic ...). As of
                        2026-12-17 every tier gives 5 and 5; a culture's tome, a pact and General Research none
        kind            "Culture", "Pact" or "General", by its Tags: TomeOfWonders.CulturalResearch; TomeOfWonders.Tomes.Special,
                        which General Research has with TomeOfWonders.Tomes.General (the Crystal and Eldritch Pacts, Pirate
                        Bond). None on a tome of affinities
        culture         a culture's tome: the Screen Name of the culture (TFactionPropertyGiver, Type Culture) whose own
                        tome it is, or whose sub-culture's (Type SubCulture, of the culture whose Unlock Settings list it):
                        a giver holds its tome. As Cultures.json names it (unitextras.py)
        sub_culture     and the sub-culture's, as Cultures.json names it (Monarchy, Federate); none for a culture of one
                        tome (High, Barbarian, Industrious, Architect)
        skill_icons     {skill name: icon}: the Large Icon Link of each skill the dump gives no spell, unit, structure or
                        siege project (Empire Bonuses: Mentorship, Dragon Infusion; a skill standing for several spells),
                        found by its Screen Name among the TGridSkills whose Group Link is the tome; written to
                        Icons/TomeSkillIcons/<icon>.png, where missing
        requirement     what the empire's affinities must be for it to be offered (affinity_requirement): a list of which
                        any one will do, {"of": [affinities], "value": n, "any": k}: k of them at n or more (the Tome of the
                        Goddess of Nature: Nature 8; the Tome of the Cosmos: all six at 2, or any three at 6), or {"of":
                        [affinities], "total": n}: n together (a tome of two affinities). None on one that asks for none
                        (tiers I and II)
    tiers       {tier: {"tomes": n, "most": n}}: how many tomes an empire has before it is offered a tier's (tome_tiers)
                and the most it can have of the tier (tier V: 1)
    waivers     {trait id: {tier: {"of", "value", "any"}}}: a trait that has its empire offered a tier's tomes whatever they
                require, once its affinities are so (Empire of the Cosmos: tier III with 1 of each of the six, IV with 2, V
                with 3)
    ascensions  {hero skill id: [tome ids]}: the tomes of an Ascension, one of which the empire must have researched for its
                heroes to be offered it: each TPlayerEmpireHeroBonusTrait but a Secret Spell (`bonus_trait_kinds`: one whose
                filter names an artifact token's tag), its Hero Skills (the dump's
                HeroSkills.json, by resid), and the tomes whose Tags hold a tag its Availability Tag Filter names (One or
                More of them: every filter is so as of 2026-12-17; another shape is reported and left out). Lowest tier
                first. The filter names tags several tomes share: Warlord Commands takes the five with
                TomeOfWonders.Tomes.Chaos.WarlordTome (the Tomes of the Warlord, Chaos Channeling, Devastation, Revelry
                and the Horde), Ascended Subjugator the Tome of the Cleansing Flame with the Crusade's
"""
import argparse, collections, datetime, json, os, re, struct, sys

import aow4diff, tooltips
from citytree import Game, fields, refs, names, value, hexid, tags, msgid
from spells import holders
from unitextras import screen_text, subculture_givers

TOKENS = {'Tactical Casting Points Token': 'tactical', 'Strategic Casting Points Token': 'strategic'}
CULTURE, SPECIAL, GENERAL = 'TomeOfWonders.CulturalResearch', 'TomeOfWonders.Tomes.Special', 'TomeOfWonders.Tomes.General'
SLUGS = ('spell_slug', 'unit_slug', 'upgrade_slug', 'siege_project_slug')
CONTAINS = re.compile(r"^Contains '([^']+)'")


def tome_kind(tg):
    """a tome's kind by its Tags: Culture, General (General Research, which is Special too), Pact (the other Special
    ones: Crystal, Eldritch, Pirate Bond), else None (an affinity's)"""
    if CULTURE in tg: return 'Culture'
    if GENERAL in tg: return 'General'
    if SPECIAL in tg: return 'Pact'
    return None


def token_id(node):
    """a token link's id, stored as 8 bytes (low word first)"""
    raw = bytes.fromhex(node[1][2:]) if node[0] == 'v' else node[1] if node[0] == 'x' else b''
    if len(raw) < 8: return None
    lo, hi = struct.unpack('<II', raw[:8])
    return '%08X%08X' % (hi, lo)


def casting_points(game, rid, warn):
    """{tactical, strategic}: the casting points the tome's Initial Side Properties give"""
    out = collections.Counter()
    for n, p in refs(fields(game.node(rid)).get('Initial Side Properties')):
        if p not in game.raw or game.cls(p) != 'TSideTokenGiverProperty': continue
        block = fields(game.node(p)).get('Tokens')
        for label, own, item in (block[2] if block and block[0] == 'o' else []):
            f = fields(item) if item[0] == 'o' else {}
            token, amount = f.get('field_10'), value(f.get('field_11'))
            tid = token_id(token) if token else None
            if not tid or not amount: continue
            kind = TOKENS.get(game.name(tid).strip() if tid in game.raw else '')
            if kind: out[kind] += int(amount)
            else: warn.append('%s gives the token %s (%s), not a casting point' % (game.name(p).strip(), tid, game.name(tid) if tid in game.raw else '?'))
    return dict(out)


def any_of(lines):
    """the tags a tag filter takes one or more of, or None for a filter of another shape"""
    want = []
    for line in lines:
        m = CONTAINS.match(line)
        if m: want.append(m.group(1))
        elif line not in ('One or More', 'Always'): return None
    return want


def bonus_trait_kinds(game):
    """{TPlayerEmpireHeroBonusTrait: kind}: an Ascension's Availability Tag Filter names a tome's tag (a TGridSkillGroup's),
    a Secret Spell's a Shrouded Isle artifact's (a TTokenDefinition's: "SecretsOfTheArchmagesArtifacts.ZaethylArtifact").
    Told apart so since 2026-12-26 (the maintainer: "Yes, do all three"; was "Secret Spell" in the trait's name); None for
    one whose filter names neither, or is of another shape. Shared with heroskills.py"""
    holder = {}
    for cls, kind in (('TGridSkillGroup', 'Ascension'), ('TTokenDefinition', 'Secret Spell')):
        for r in game.of_class(cls):
            for t in tags(fields(game.node(r)).get('Tags')): holder.setdefault(t, kind)
    out = {}
    for b in game.of_class('TPlayerEmpireHeroBonusTrait'):
        tf = fields(game.node(b)).get('Availability Tag Filter')
        kinds = {holder[t] for t in any_of(tf[1] if tf and tf[0] == 'f' else ()) or () if t in holder}
        out[b] = kinds.pop() if len(kinds) == 1 else None
    return out


def affinity_tags(game):
    """{affinity definition: the empire's text icon of it (empirearcana)}, as a tome's affinities are written"""
    out = {}
    for r in game.of_class('THeroAttributeDefinition'):
        f = fields(game.node(r))
        if 'Affinity Requisite' in names(f.get('Requisites')):
            out[r] = next(value(fields(game.node(i)).get('field_3')) for n, i in refs(f.get('Empire TML Icon Link')))
    return out


def entries(node):
    """the entries of a list object ({CurID, Entries})"""
    got = fields(node).get('Entries')
    return [fields(e) for e in (got[1] if got and got[0] == 'l' else [])]


def affinity_requirement(game, rid, affinities, warn):
    """a tome's requirement (its Unlock Settings), a list of which any one will do: 'Must Have Attributes' and 'Required
    Attributes' name the affinities and what each must be; 'Must Have X Attributes' how many of those named, or of all if
    none is, must have a value; 'Total Required Attributes' what those named must be together. One entry but for the Tome of
    the Cosmos, whose two are alternatives"""
    out = []
    for e in entries(fields(game.node(rid)).get('Unlock Settings')):
        mode, number = value(e.get('Mode')), lambda k: int(value(e.get(k)) or 0)
        named = [fields(v) for v in (e.get('Values') or ('l', []))[1]]
        of = [affinities[i] for v in named for n, i in refs(v.get('Attribute'))]
        if mode in ('Must Have Attributes', 'Required Attributes') and len({value(v.get('Value')) for v in named}) == 1:
            out.append({'of': of, 'value': int(value(named[0].get('Value'))), 'any': len(of)})
        elif mode == 'Must Have X Attributes': out.append({'of': of or sorted(affinities.values()), 'value': number('Value'), 'any': number('Num Attributes')})
        elif mode == 'Total Required Attributes': out.append({'of': [affinities[i] for n, i in refs(e.get('Attributes'))], 'total': number('Value')})
        else: warn.append('%s: a requirement of another shape, left out: %s' % (game.name(rid), mode))
    return out


def tome_tiers(game):
    """{tier: {tomes, most}}: the tomes an empire has before a tier is offered. Research goes by chapters, a tome chosen at
    each, the starting tome the first's; the SkillGrid Global Settings name the tier each chapter adds, by its requisite
    (Chapter 3: Tome - Tier II Requisite, so two tomes before it). most: the tier's Max Groups (tier V's 1)"""
    tier_of, out = {}, {}
    for r in game.of_class('TGridSkillGroupTier'):
        f = fields(game.node(r))
        number = int(value(f.get('Tier Number')) or 1)
        if not number: continue    # the "Default Tier"
        for n, i in refs(f.get('Tier Requisite')): tier_of[i] = number
        most = value(f.get('Max Groups'))
        out[number] = {'most': int(most)} if most else {}
    settings = fields(game.node(game.of_class('TSkillGridSettings')[0]))
    for chapter, c in enumerate(entries(fields(settings.get('Chapter Settings')).get('Chapters'))):
        for e in entries(c.get('Tier Settings')):
            for n, i in refs(e.get('Tier Requisite')): out[tier_of[i]].setdefault('tomes', chapter)
    return {str(k): out[k] for k in sorted(out)}


def tier_waivers(game, site, texts, affinities, warn):
    """{trait id: {tier: {of, value, any}}}: the traits holding a TSideAttributeProperty (its Side Properties the empire's once
    all its affinities, 'All Attributes', are at the Required Affinity Value) that gives a
    TSideIgnoreGridSkillGroupRequirementsProperty (Ignore Attributes, of a tier's tomes)"""
    ids = {t['name'].strip(): t['id'] for t in json.load(open(os.path.join(site, 'Data', 'EN', 'Traits.json'), encoding='utf-8-sig'))}
    out = {}
    for r in game.of_class('TSideAttributeProperty'):
        f = fields(game.node(r))
        ignored = [fields(game.node(i)) for n, i in refs(f.get('Side Properties')) if i in game.raw and game.cls(i) == 'TSideIgnoreGridSkillGroupRequirementsProperty']
        for g in ignored:
            if value(g.get('Ignore Attributes')) != 'true' or value(f.get('Mode')) != 'All Attributes':
                warn.append('%s: a waiver of another shape, left out' % game.name(r))
                continue
            tier = value(fields(game.node(refs(g.get('Tier Filter'))[0][1])).get('Tier Number'))
            for holder in holders(game, [r]).get(r, ()):
                if game.cls(holder) != 'TRaceTrait': continue
                out.setdefault(ids[screen_text(game, texts, holder)], {})[tier] = {
                    'of': sorted(affinities.values()), 'value': int(value(f.get('Required Affinity Value'))), 'any': len(affinities)}
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def build(game, site, texts, write_icon=lambda link: link[0][1]):
    read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
    dumped = {hexid(t['resid']): t for t in read('Data', 'EN', 'Tomes.json') if t['id']}
    warn, out = [], {}
    tome_tags = {r: set(tags(fields(game.node(r)).get('Tags'))) for r in dumped if r in game.raw}
    for r in dumped:
        if r not in game.raw: warn.append('the dump\'s %s is no tome of the game\'s' % dumped[r]['id'])

    # the culture or sub-culture whose tome it is: the giver that holds it
    culture_of = {sub: culture for culture, subs in subculture_givers(game) for sub in subs}
    owner = {}
    for r, by in holders(game, [r for r, tg in tome_tags.items() if CULTURE in tg]).items():
        for g in sorted(by):
            kind = value(fields(game.node(g)).get('Type')) if game.cls(g) == 'TFactionPropertyGiver' else None
            if kind not in ('Culture', 'SubCulture'): continue
            culture = g if kind == 'Culture' else culture_of.get(g)
            if culture is None: warn.append('%s holds %s, and no culture lists it' % (game.name(g), game.name(r)))
            else: owner.setdefault(r, []).append((culture, None if kind == 'Culture' else g))

    # the skills of each tome, by Screen Name
    grid = collections.defaultdict(dict)
    for s in game.of_class('TGridSkill'):
        f = fields(game.node(s))
        for n, g in refs(f.get('Group Link')):
            name = screen_text(game, texts, s)
            if g in dumped and name: grid[g].setdefault(name, refs(f.get('Large Icon Link')))

    affinities = affinity_tags(game)
    for r, t in dumped.items():
        if r not in game.raw: continue
        e, tg = {}, tome_tags[r]
        requirement = affinity_requirement(game, r, affinities, warn)
        if requirement: e['requirement'] = requirement
        points = casting_points(game, r, warn)
        if points: e['casting_points'] = points
        if tome_kind(tg): e['kind'] = tome_kind(tg)
        held = owner.get(r, [])
        if len(held) > 1: warn.append('%s is held by several cultures: %s' % (t['id'], held))
        if held:
            culture, sub = held[0]
            e['culture'] = screen_text(game, texts, culture)
            if sub: e['sub_culture'] = screen_text(game, texts, sub)
        elif CULTURE in tg: warn.append('no culture holds the culture tome %s' % t['id'])
        icons = {}
        for s in t.get('skills', []):
            if any(k in s for k in SLUGS): continue
            link = grid[r].get(s['name'].strip())
            icon = write_icon(link) if link else None
            if icon: icons[s['name']] = icon
            else: warn.append('no icon for %s\'s skill %s' % (t['id'], s['name']))
        if icons: e['skill_icons'] = icons
        if e: out[t['id']] = e

    skills = {hexid(s['resid']): s['id'] for s in read('Data', 'EN', 'HeroSkills.json') if s.get('resid')}
    ascensions = {}
    kinds = bonus_trait_kinds(game)
    for b in game.of_class('TPlayerEmpireHeroBonusTrait'):
        name = game.name(b)
        if kinds[b] == 'Secret Spell': continue
        f = fields(game.node(b))
        tf = f.get('Availability Tag Filter')
        want = any_of(tf[1] if tf and tf[0] == 'f' else ())
        if want is None:
            warn.append('%s: a tome filter of another shape, left out: %s' % (name, tf[1]))
            continue
        found = sorted((dumped[r] for r, tg in tome_tags.items() if tg & set(want)), key=lambda t: (t.get('tier') or 0, t['name']))
        if not found:
            warn.append('%s: no tome has a tag its filter names (%s)' % (name, ', '.join(want)))
            continue
        for n, s in refs(f.get('Hero Skills')):
            if s in skills: ascensions[skills[s]] = [t['id'] for t in found]
            else: warn.append('%s gives %s, which the dump has not' % (name, n))
    return {'tomes': out, 'tiers': tome_tiers(game), 'waivers': tier_waivers(game, site, texts, affinities, warn), 'ascensions': ascensions}, warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game, texts = Game(cfg, acp), tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    game.cfg = cfg
    from ancientwonders import GameIcons
    images, folder = GameIcons(game), os.path.join(site, 'Icons', 'TomeSkillIcons')
    os.makedirs(folder, exist_ok=True)
    def write_icon(link):
        return link[0][1] if link and images.write(link, folder, link[0][1]) else None
    data, warn = build(game, site, texts, write_icon)
    path = os.path.join(site, 'Data', 'GEN', 'TomeExtras.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, **data}, f, indent=1, ensure_ascii=False)
        f.write('\n')
    tomes = data['tomes']
    count = lambda k: sum(k in e for e in tomes.values())
    points = collections.Counter(json.dumps(e['casting_points'], sort_keys=True) for e in tomes.values() if 'casting_points' in e)
    print('%d tomes -> %s' % (len(tomes), path))
    print('  casting points: %s' % '; '.join('%s (%d)' % kv for kv in points.items()))
    print('  kinds: %s' % ', '.join('%s %d' % kv for kv in sorted(collections.Counter(e['kind'] for e in tomes.values() if 'kind' in e).items())))
    print('  cultures: %s' % '; '.join(sorted('%s %s' % (e['culture'], e.get('sub_culture', '-')) for e in tomes.values() if 'culture' in e)))
    print('  tiers: %s; waived by %s' % (data['tiers'], ', '.join(data['waivers'])))
    print('  skill icons: %s' % ', '.join('%s (%s)' % (n, t) for t, e in tomes.items() for n in e.get('skill_icons', {})))
    print('  %d Ascensions, %d tomes' % (len(data['ascensions']), len({t for v in data['ascensions'].values() for t in v})))
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
