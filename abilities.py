"""The unit abilities the game's texts link to that the DUMPALL dump leaves out, for an aow4db-style website: read from
the live game with a mod on top if one is given.

    python abilities.py --site PATH [--acp MOD.acp | --no-mod] [--check]

The dump writes only the abilities units have from the start. One a unit gains in play (Paragon of Strife's Infernal
Blaze) is in no unit's list, so a link to it ("gain the [hyperlink,GLOBAL.PROPERTIES.INFERNAL_BLAZE]Infernal
Blaze[/hyperlink] ability") had only its name and description to show. This writes each such ability as
Data/EN/Abilities.json has it, to Data/GEN/LinkedAbilities.json, and its icon to Icons/UnitIcons/<icon id>.png:

    name, slug (the ability's id), description, damage ("18<damagefire></damagefire> "), accuracy ("100%", "Always
    Hits"), range, actionPoints ("<singleuseaction></singleuseaction>"), requisites, notes (cooldown, once per
    battle, Zone of Control, line of sight), modifiers ({name, description}: the effects its tooltip lists in the game,
    its own and its default plugin's), icon, tags (the DataStoreTags texts link it by)

A dump passive may share the ability's name (the Seamare's Water Shift gives the Water Shift ability on Ocean; Fire
Hex is the status the Fire Hex ability inflicts): the ability is still written, and its tags tell the website which
of the two a link means.

So is an ability a unit enchantment gives that the dump has no copy of (Staves of Mending's Mending Touch: the dump's of
that name is a hero skill's), so a unit card shows it with the enchantment; its tag only if a link by it opens it.

And Data/GEN/AbilityExtras.json, what the site needs of abilities that the dump doesn't say:

    actions       what an ability costs to use, by its icon tag in actionPoints: {tag, name, text}, in the game's words
                  ("Single Action", "Ability costs a single action point. The unit's turn ends afterwards.")
    medals        the medal ranks' names: {"2": "Soldier", ... "6": "Legend"}, as the dump's medal_rewards_2 ... _6
    unit_classes  the passives that are a unit's class (Fighter, Tower): [{slug, name}], those a unit type (TUnitType)
                  asks for by its requisites
    unit_types    those that are what a unit is (Animal, Undead): the other secondary passives with a text in the
                  classes' group (UPGRADES_CORE_UNITPROPERTIES@)
    deprecated    the "DEPRECATED UNIT!" passives, the same: a unit with one is not in the game
    texts         {slug: text}: the game's description where the dump's has lost words (Dire Queen's "+25 Hit
                  Points per defending Penguin at the start of combat" is "per defending at the start of" in the dump)
    culture_passives  the passives a culture or sub-culture gives all its heroes and rulers (its giver's Hero Unit Property
                  Link) that the dump lacks, as no unit has them: name, slug, description, icon (exported as above) and
                  given_by, the culture as the site names a source. Master Summoner is Mystic Summoning's: no text of the
                  game tells of it, it only stands on the hero (the hero skill of that name is disabled)

An ability is a TAbilityProperty; linked means a game text names its DataStoreTag ({GLOBAL.PROPERTIES.<tag>...}).
Texts are filled in as all.json's are (alltexts.Texts). Run it before alltexts.py, which leaves these abilities out of
the concept tooltips: the site opens the ability's own tooltip, as the game does.
--check compares what it would write with the dump's own abilities of the same name, and writes nothing.
"""
import argparse, collections, json, os, re, struct, sys

import aow4diff, alltexts, clbicons, enchantments, realmtraits, tmlicons, tooltips
from citytree import Game, fields, refs, value, msgid, hexid
from unitextras import subculture_givers

# AbilityType, left out at its default 0
ACTIONS = {0: 'repeatingaction', 1: 'singleuseaction', 2: 'fullaction', 3: 'fullactioncontinue', 4: 'freeaction',
           5: 'leaveoneaction'}
# a TCombatDamageBlock's fields, in the order the dump writes them, with their text icons
DAMAGE = [('Physical', 'damagephysical'), ('Blight', 'damageblight'), ('Shock', 'damagelightning'),
          ('Fire', 'damagefire'), ('Spirit', 'damagespirit'), ('Frost', 'damagefrost')]
# an accuracy setting's Accuracy left out: the schema has no defaults for fractions, the dump shows 90% (1086 times)
DEFAULT_ACCURACY = 0.9
# what an ability costs to use, in the game's order: its icon tag, its name's text and its description's
COSTS = [('singleuseaction', 'INTERFACE@ABILITY@SINGLE_ACTION', 'CONCEPT@ACTION_POINTS@DESCRIPTION_SINGLE'),
         ('repeatingaction', 'INTERFACE@ABILITY@ABILITY_REPEATING', 'CONCEPT@ACTION_POINTS@DESCRIPTION_REPEATING'),
         ('fullaction', 'INTERFACE@ABILITY@FULL_ACTION', 'CONCEPT@ACTION_POINTS@DESCRIPTION_FULL'),
         ('fullactioncontinue', 'INTERFACE@ABILITY@FULL_ACTION_CONTINUE', 'CONCEPT@ACTION_POINTS@DESCRIPTION_FULL_ACTION_CONTINUE'),
         ('leaveoneaction', 'INTERFACE@ABILITY@LEAVE_ONE_ACTION_POINT', 'CONCEPT@ACTION_POINTS@DESCRIPTION_LEAVE_ONE'),
         ('freeaction', 'INTERFACE@ABILITY@FREE_ACTION', 'CONCEPT@ACTION_POINTS@DESCRIPTION_FREE')]
# the medal ranks, as the dump numbers them (medal_rewards_2 ... _6)
MEDALS = {n: 'INTERFACE@HUD_UNITPANEL@' + k for n, k in ((2, 'TROOPER'), (3, 'VETERAN'), (4, 'EXPERT'), (5, 'ELITE'), (6, 'LEGEND'))}
UNIT_TEXTS, DEPRECATED = 'UPGRADES_CORE_UNITPROPERTIES@', 'UPGRADES_CORE_UNITPROPERTIES@UNUSED@NAME'


def dump_links(s):
    """links as the dump writes them ("<hyperlink>Magic</hyperlink>"): the site shows requisites and notes as they are"""
    return re.sub(r'\[hyperlink,[^\]]*\](.*?)\[/hyperlink\]', r'<hyperlink>\1</hyperlink>', s)


def linked_tags(texts):
    return {m.group(1) for s in texts.values() for m in re.finditer(r'\{GLOBAL\.PROPERTIES\.([A-Za-z0-9_]+)', s)}


class Abilities:
    def __init__(self, game, T):
        self.game, self.T = game, T

    def text(self, mid, vals=None):
        """a text by its id, filled in and written as all.json's are"""
        if mid not in self.T.T: return ''
        s = self.T.fill(self.T.T[mid], vals or {}, mid)
        return alltexts.site_markup(s).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')

    def link(self, rid, field):
        t = self.T.link_text(rid, field)
        return alltexts.site_markup(t or '').replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')

    def plugin(self, f):
        """the ability's default plugin, which can hold its damage, more requisites (Exsanguinate's Single Shot) and more
        modifiers (Mind Shattering Truth's Unblockable Damage)"""
        p = refs(f.get('DefaultPluginLink'))
        return fields(fields(self.game.node(p[0][1])).get('Plugin')) if p and p[0][1] in self.game.raw else {}

    def damage(self, f):
        """the primary effect's damage, else that of the default plugin's first effect that deals some"""
        for n, rid in refs(f.get('PrimaryEffectLink')) + refs(self.plugin(f).get('Effects')):
            if rid not in self.game.raw: continue
            block = next((v for l, o, v in self.game.node(rid)[2] if o == 'TCombatDamageBlock' or
                          (v and v[0] == 'o' and v[1] == 'TCombatDamageBlock')), None)
            got = fields(block)
            dealt = ''.join('%s<%s></%s> ' % (value(got[k]), tag, tag) for k, tag in DAMAGE
                            if value(got.get(k)) not in (None, '0'))
            if dealt: return dealt
        return ''

    def modifiers(self, f):
        """the modifiers the game's tooltip shows (Display In Ability Tooltips, true unless written), as an ability of the
        dump has them, but for what a unit or item adds to its own copy"""
        out = []
        for n, rid in refs(f.get('Modifiers')) + refs(self.plugin(f).get('Ability Modifiers')):
            if rid not in self.game.raw or value(fields(self.game.node(rid)).get('Display In Ability Tooltips')) == 'false': continue
            name = alltexts.plain_name(self.link(rid, 'Effect Name'))
            if name: out.append({'name': name, 'description': self.link(rid, 'Effect Description')})
        return out

    def entry(self, rid):
        g, f = self.game, fields(self.game.node(rid))
        acc = refs(f.get('AccuracySettingsLink'))
        af = fields(g.node(acc[0][1])) if acc and acc[0][1] in g.raw else {}
        # no accuracy setting (Whirlwind): it hits where the unit stands
        cant_miss = not af or value(af.get('Miss Type')) == "Can't Miss"
        if cant_miss:
            accuracy = self.text('INTERFACE@TEXT@ALWAYS_HITS')
        else:
            accuracy = '%d%%' % round(float(value(af.get('Accuracy')) or DEFAULT_ACCURACY) * 100)
        rng = fields(af.get('Range Data'))
        low, high = int(value(rng.get('Min Range')) or 1), int(value(rng.get('Max Range')) or (7 if af else 0))
        notes = []
        # line of sight changes only the accuracy of an ability that can miss: a Direct Fire one's (the type left out
        # at its default), not an Indirect Fire one's or a ranged one's that ignores it (Bombard)
        los = value(af.get('Line Of Sight Type')) or 'Direct Fire'
        if not cant_miss and los == 'Direct Fire': notes.append(self.text('TACTICAL@ABILITY@AFFECTED_LINE_OF_SIGHT'))
        if not cant_miss and (los == 'Indirect Fire' or los == 'Ignore' and high > 1):
            notes.append(self.text('TACTICAL@ABILITY@NO_LINE_OF_SIGHT_PENALTIES'))
        if value(f.get('BlockedWhenEngaged')) == 'true': notes.append(self.text('TACTICAL@ABILITY@BLOCKED_WHEN_ENGAGED'))
        once = value(f.get('OncePerBattleType'))
        cooldown = value(f.get('Cooldown')) or ('0' if value(f.get('AllowZeroCooldowns')) == 'true' else None)
        if once: notes.append(self.text('INTERFACE@ABILITY@ONLY_USE_ONCE_PER_BATTLE'))
        elif cooldown: notes.append(self.text('INTERFACE@GENERIC@COOLDOWN', {'{INT_turns}': cooldown}))
        start = value(f.get('StartingCooldown'))
        if start:    # its turns only when they differ from the cooldown's
            notes.append(self.text('INTERFACE@ABILITY@STARTS_ON_COOLDOWN') + ('' if start == cooldown else ': %s<turn></turn>' % start))
        requisites = list(dict.fromkeys(self.link(i, 'Screen Name Link') for n, i in
                                        refs(f.get('Requisites')) + refs(self.plugin(f).get('Requisites')) if i in g.raw))
        icon = refs(f.get('Large Icon Link'))
        return {'name': alltexts.plain_name(self.link(rid, 'Screen Name')), 'slug': rid,
                'description': self.link(rid, 'Screen Description'), 'damage': self.damage(f),
                'accuracy': accuracy, 'range': '%d-%d' % (low, high) if 1 < low < high else str(high),
                'actionPoints': '<%s></%s>' % ((ACTIONS[int(value(f.get('AbilityType')) or 0)],) * 2),
                'requisites': [{'requisite': dump_links(r)} for r in requisites if r],
                'notes': [{'note': dump_links(n)} for n in notes],
                'modifiers': self.modifiers(f), 'icon': icon[0][1] if icon else None}


def icon_images(cfg):
    """the gameplay icon libraries: {library: (Library, {image: texture}, {atlas: {id: image}})}"""
    out = {}
    for path in clbicons.libraries(cfg['game']):
        lib = tmlicons.library_name(path)
        if lib and lib.startswith('GAMEPLAY_ICONS'):
            library = clbicons.Library(path)
            out[lib] = (library, dict(library.images()), realmtraits.atlas_names(path))
    return out


def icon_image(raw, libraries):
    """an icon resource's image, by its atlas and id (the id counts one more than the atlas's record)"""
    m = tmlicons.TXA.search(raw)
    if not m or m.group(1).decode() not in libraries: return None
    library, images, ids = libraries[m.group(1).decode()]
    at = m.end()
    length = struct.unpack_from('<I', raw, at)[0]
    ident = struct.unpack_from('<I', raw, at + 4 + length)[0] if at + 8 + length <= len(raw) else 0
    name = ids.get(int(m.group(2)), {}).get(ident - 1)
    return (library, images[name]) if name in images else None


def plain(s): return re.sub(r'\s+', ' ', re.sub(r'\[/?hyperlink[^\]]*\]|<[^>]+>', '', s or '')).strip()


def check(abilities, dump):
    """the entries of the abilities the dump has by a name only one ability has, against the dump's"""
    by_name = collections.defaultdict(list)
    for rid in abilities.game.of_class('TAbilityProperty'):
        by_name[alltexts.plain_name(abilities.link(rid, 'Screen Name'))].append(rid)
    dumped = collections.defaultdict(list)
    for a in dump: dumped[a.get('name')].append(a)
    same, differ = collections.Counter(), collections.defaultdict(list)
    for name, rids in by_name.items():
        if len(rids) != 1 or len(dumped.get(name, [])) != 1 or 'accuracy' not in dumped[name][0]: continue
        mine, theirs = abilities.entry(rids[0]), dumped[name][0]
        for k in ('damage', 'accuracy', 'range', 'actionPoints', 'icon'):
            if (mine[k] or '').strip() == (theirs.get(k) or '').strip(): same[k] += 1
            else: differ[k].append((name, mine[k], theirs.get(k)))
        for k in ('requisites', 'notes'):
            key = k[:-1]
            a, b = sorted(plain(x[key]) for x in mine[k]), sorted(plain(x[key]) for x in theirs.get(k) or [])
            if a == b: same[k] += 1
            else: differ[k].append((name, a, b))
    for k in ('damage', 'accuracy', 'range', 'actionPoints', 'icon', 'requisites', 'notes'):
        print('%-12s %4d same, %3d differ' % (k, same[k], len(differ[k])), *differ[k][:4], sep='\n    ' if differ[k] else '')


def shown_words(s): return re.findall(r"[\w'%+-]+", plain(s))


def lost_texts(abilities, dump):
    """{slug: the game's description} of the dump's abilities whose own has lost words: the same words in the same order
    but for some missing. Not one with a value that isn't filled in (that is the game's, {TAG>...}, in a colour)"""
    by, texts, out = enchantments.ability_resources(abilities.game), {}, {}
    for a in dump:
        slug, said = a['slug'], shown_words(a.get('description'))
        if not said: continue
        rid = slug.upper() if re.fullmatch('[0-9a-fA-F]{16}', slug) else enchantments.ability_of(abilities.game, slug, by, only=True)
        if rid not in abilities.game.raw: continue
        if rid not in texts: texts[rid] = abilities.link(rid, 'Screen Description')
        full = shown_words(texts[rid])
        rest = iter(full)
        if len(said) < len(full) and '{' not in texts[rid] and all(w in rest for w in said): out[slug] = dump_links(texts[rid])
    return out


def extras(abilities, dump, units):
    """AbilityExtras.json (the docstring)"""
    game = abilities.game
    classes = {i for t in game.of_class('TUnitType') for n, r in refs(fields(game.node(t)).get('Requisites')) if r in game.raw
               for m, i in refs(fields(game.node(r)).get('Property Link'))}
    names = {a['slug']: a['name'] for a in dump}
    kinds = {'unit_classes': [], 'unit_types': [], 'deprecated': []}
    for field in ('primary_passives', 'secondary_passives'):    # what a unit is stands by its name, not among its passives
        for slug in dict.fromkeys(p['slug'] for u in units for p in u.get(field) or []):
            text = msgid(fields(game.node(slug.upper())).get('Screen Name')) or '' if slug.upper() in game.raw else ''
            kind = ('deprecated' if text == DEPRECATED else None if field == 'primary_passives' or not text.startswith(UNIT_TEXTS)
                    else 'unit_classes' if slug.upper() in classes else 'unit_types')
            if kind and not any(e['slug'] == slug for e in kinds[kind]): kinds[kind].append({'slug': slug, 'name': names[slug]})
    return {'actions': [{'tag': tag, 'name': abilities.text(name), 'text': abilities.text(text)} for tag, name, text in COSTS],
            'medals': {str(n): abilities.text(t) for n, t in MEDALS.items()},
            **{k: sorted(v, key=lambda e: (e['name'], e['slug'])) for k, v in kinds.items()},
            'texts': lost_texts(abilities, dump)}


def culture_passives(abilities, dump):
    """AbilityExtras.json's culture_passives (the docstring)"""
    game, have, out = abilities.game, {a['slug'].upper() for a in dump}, {}
    name = lambda r: alltexts.plain_name(abilities.link(r, 'Screen Name'))
    of_culture = {s: name(culture) + ': ' for culture, subs in subculture_givers(game) for s in subs}
    given = collections.defaultdict(list)    # what a dynamic group gives a unit, by the group
    for d in game.of_class('TUnitDynamicPropertyGroupData'):
        f = fields(game.node(d))
        for _, group in refs(f.get('Dynamic Group Link')): given[group] += [i for _, i in refs(f.get('Properties'))]
    for giver in game.of_class('TFactionPropertyGiver'):
        f = fields(game.node(giver))
        if value(f.get('Type')) != 'Culture' and giver not in of_culture: continue
        todo, seen = [i for _, i in refs(f.get('Hero Unit Property Link'))], set()
        while todo:
            r = todo.pop(0)
            if r in seen or r not in game.raw or r in have or game.cls(r) == 'TAbilityProperty': continue
            seen.add(r)
            p = fields(game.node(r))
            shown = value(p.get('Display in Unit Panel')) != 'false'
            e = {'name': name(r), 'slug': r, 'description': abilities.link(r, 'Screen Description')}
            if shown and e['name'] and e['description']:
                icon = refs(p.get('Large Icon Link'))
                e = out.setdefault(r, dict(e, icon=icon[0][1] if icon else None, given_by=[]))
                e['given_by'].append({'kind': 'Culture', 'name': of_culture.get(giver, '') + name(giver)})
            else: todo += given.get(r, []) + [i for _, i in refs(p.get('List'))]
    return sorted(out.values(), key=lambda e: (e['name'], e['slug']))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--check', action='store_true', help='compare with the dump\'s own abilities, write nothing')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    T = alltexts.Texts(game, tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else ''))
    abilities = Abilities(game, T)
    dump = json.load(open(os.path.join(site, 'Data', 'EN', 'Abilities.json'), encoding='utf-8-sig'))
    if args.check: return check(abilities, dump)

    # the dump's active abilities by name: a passive of the same name is another thing (the Seamare's Water Shift, which
    # gives the Water Shift ability on Ocean; Fire Hex, the status the Fire Hex ability inflicts)
    dumped = {a['name'].split('^')[0].strip().lower() for a in dump if a.get('name') and a.get('actionPoints')}
    tags = linked_tags(T.T)
    entries = {}
    for rid in game.of_class('TAbilityProperty'):
        tag = value(fields(game.node(rid)).get('DataStoreTag'))
        if tag not in tags: continue
        e = abilities.entry(rid)
        if e['name'] and e['name'].lower() not in dumped:
            entries.setdefault(e['name'], dict(e, tags=[]))['tags'].append(tag)
    # and the abilities unit enchantments give that the dump has no copy of: Staves of Mending's Mending Touch (+15
    # Temporary Hit Points) and Tuning Kits' Overcharge (a Construct, range 1), whose names the dump has for hero skills'
    # (+25; any non-hero unit, range 2) (2026-12-25, the maintainer: "The 4 unit card and enchantment issues should also
    # be fixed"). A tag goes with the one a link by it opens, the game's first (alltexts' in_group): both are, so
    # Tuning Kits' and Staves of Mending's texts open them, and so does the Order hero skill's Mending Touch link
    held = enchantments.site_abilities(game, dump)
    for s in json.load(open(os.path.join(site, 'Data', 'EN', 'Spells.json'), encoding='utf-8-sig')):
        if 'Unit Enchantment' not in s.get('spellType', ''): continue
        for up in enchantments.unit_upgrades(game, hexid(s['resid'])):
            for rid in enchantments.upgrade_properties(game, up):
                if game.cls(rid) != 'TAbilityProperty' or rid.lower() in held: continue
                e = abilities.entry(rid)
                if not e['name'] or e['name'] in entries: continue
                tag = value(fields(game.node(rid)).get('DataStoreTag'))
                entries[e['name']] = dict(e, tags=[tag] if tag in tags and T.in_group('PROPERTIES', tag)[0] == rid else [])
    for e in entries.values(): e['tags'] = sorted(set(e['tags']))
    entries = sorted(entries.values(), key=lambda e: e['name'])
    passives = culture_passives(abilities, dump)
    libraries, icons = icon_images(cfg), 0
    for e in entries + passives:
        out = os.path.join(site, 'Icons', 'UnitIcons', '%s.png' % e['icon'])
        found = icon_image(game.raw[e['icon']], libraries) if e['icon'] in game.raw else None
        if not os.path.exists(out) and found and found[1]['format'] == clbicons.RGBA:
            clbicons.write_png(out, found[1]['width'], found[1]['height'], found[0].pixels(found[1]))
            icons += 1
        if not os.path.exists(out): print('  no icon for', e['name'])
    path = os.path.join(site, 'Data', 'GEN', 'LinkedAbilities.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(entries, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d abilities the texts link to that the dump leaves out (%d icons exported) -> %s' % (len(entries), icons, path))

    more = extras(abilities, dump, json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig')))
    more['culture_passives'] = passives
    path = os.path.join(site, 'Data', 'GEN', 'AbilityExtras.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(more, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d unit classes, %d types, %d "deprecated" passives, %d texts the dump lost words of, %d passives only a culture\'s '
          'heroes have (%s) -> %s' % (len(more['unit_classes']), len(more['unit_types']), len(more['deprecated']), len(more['texts']),
                                     len(passives), ', '.join(e['name'] for e in passives), path))


if __name__ == '__main__':
    main()
