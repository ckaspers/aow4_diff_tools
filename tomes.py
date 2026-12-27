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
from citytree import Game, fields, refs, value, hexid, tags, msgid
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

    for r, t in dumped.items():
        if r not in game.raw: continue
        e, tg = {}, tome_tags[r]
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
    return {'tomes': out, 'ascensions': ascensions}, warn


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
    print('  skill icons: %s' % ', '.join('%s (%s)' % (n, t) for t, e in tomes.items() for n in e.get('skill_icons', {})))
    print('  %d Ascensions, %d tomes' % (len(data['ascensions']), len({t for v in data['ascensions'].values() for t in v})))
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
