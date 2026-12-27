"""What the dumps lack, read from the game itself, without the mod (V) and with it (M):
  cache/figures.json     {V, M: {unit resid: figures}}
  cache/affinity.json    the Architect units' attacks, vanilla (the mod's are the site's AffinityAttacks.json)
  cache/skills.json      {V, M: {tome resid: {skill name: [Can Be Starting Skill, Show on Tome Unlock]}}}: the sheet's Start and Unlock
  cache/upkeep.json      {V, M: {spell resid: {resource: amount}}}, a unit enchantment's for each unit it is on
  cache/hidden.json      {spell resid: sentence}: changes the game's texts don't tell (HIDDEN below), with the values of both sides
  cache/hidden_abilities.json    {ability, as the dump's slugs begin: sentence}: the same for the units' abilities (HIDDEN_ABILITIES)
  cache/passives.json    [tag]: the unit properties only the mod has, whose texts the site's concept_tooltips.json holds
  cache/traits.json      the race traits' hidden changes and the Visions (traits.py)
  cache/empire.json      the Empire Tree's skills and their hidden changes (empiretree.py)
  cache/heroes.json      the rulers' and heroes' skills and abilities, base stats and hidden changes (heroes.py)
  cache/governance.json  the governors and the ambitions (governance.py)
  cache/structures.json  what the dump lacks of the city structures, Special Province Improvements and siege projects (structures.py)
  cache/shops.json       what the world map's shops sell (shops.py)
  cache/forge.json       the Item Forge's infusions, their points, materials and items (forge.py)
  cache/misc.json        the rows of the World Map and Mechanics tabs (misc.py)
  cache/radius.json      {spell resid: radius} for a text whose radius the dump leaves out ("a -hex radius")
The mod is its .acp in Steam's Workshop folder, the version players have (empiretree.live_mod), or the one given.

  python -X utf8 game_extras.py "<folder of a DUMPALL without the mod>" ["<mod.acp>"]    after a game update or a change of the mod"""
import json, os, sys, shutil, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path.insert(0, TOOLS); os.chdir(TOOLS)
import aow4diff, affinityattacks, tooltips, unitextras
sys.path.append(HERE); import traits, empiretree, heroes, governance, structures, shops, forge, misc
from affinityattacks import Game, hexid, fields, refs
from citytree import value, snake
from spells import resources, unit_upgrades
van = sys.argv[1]
cfg = aow4diff.load_config()
ACP = sys.argv[2] if len(sys.argv) > 2 else empiretree.live_mod(cfg)
print('the mod:', ACP, flush=True)
acp_dir = os.path.dirname(ACP)
AP = {"'None'": 0, "'One'": 1, "'All'": 3}
# spell (its internal resource): the values, each (resource, path to the field), and what to say of them ({0} vanilla, {1} the mod)
HIDDEN = {
    'Astral Divination': ([('0000048D000008EE', 'Count')], 'Same effect, now generates {1} instead of {0} Echoes.'),
    'Cascading Power': ([('0000041B0000158B', 'field_1/Shock')], 'Same effect, now deals {1} instead of {0} damage per stack.'),
    'Devouring Void': ([('0000041B000017BC', 'field_1/Physical')], 'Same effect, Devouring Void damage increased from {0} to {1}.'),
    'Greater Reanimation': ([('0000049700000959', 'ActionPoints'), ('0000049700000956', 'ActionPoints')],
                            'Same effect, Corrupt Soul now has {1} AP instead of {0}, Undead units {3} instead of {2}.'),
    'Ritual of the Gloomveil': ([('000004930000070F', 'Tier')], 'Same effect, no longer has a Spell Tier (related to Mystic Potential).'),
    'Holy Aura': ([('000004C000000497', 'Stacks With Self')], 'Same effect, the Status RES now stacks with itself.')}
# ability: the same, a sentence that goes on after "Same effect, "; "Modifiers?<id>" asks whether the list has that one
HIDDEN_ABILITIES = {
    'Summon Totem Animal - Ability': ([('000004970000019C', 'Action Points')], 'now spawns with {1} AP instead of {0}'),
    'Power Cleave - Ability': ([('0000041B00000C22', 'Modifiers?000003EB0000054A')], 'now ignores Charge Resistance'),
    'Essence Pull - Ability': ([('0000049700001B45', 'Property Filter/Forbidden Properties?000004A600000B7A')], 'can no longer target units that cannot be displaced'),
    'Forbidden Tome - Ability': ([('000003E300005755', 'Area/field_1')], 'its Renew spell now has a {1}-hex radius')}
RADIUS = {'Inspiring Chant': '0000041B000019FF'}
def at(game, r, path):
    """(value, default) of a field; None where the resource leaves it out"""
    n = game.node(r); path, _, one = path.partition('?')
    for k in path.split('/'): n = fields(n).get(k)
    if one: return one in [i for _, i in refs(n)], None
    return (None, None) if n is None else (n[1], n[2] if len(n) > 2 else None)
texts = tooltips.load_texts(cfg['game'], '')
save = lambda name, x: json.dump(x, open(f'{HERE}/cache/{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
skills, upkeep, figures, games, side_texts = {}, {}, {}, {}, {}
for side, acp in (('V', None), ('M', ACP)):
    game = games[side] = Game(cfg, acp); game.cfg = cfg
    names = side_texts[side] = tooltips.load_texts(cfg['game'], acp_dir) if acp else texts    # the mod renames some
    s = skills[side] = {}
    for r in game.of_class('TGridSkill'):
        f = fields(game.node(r)); name = unitextras.screen_text(game, names, r)
        flags = [int(value(f.get(k)) == 'true') for k in ('Can Be Starting Skill', 'Show on Tome Unlock')]
        for _, g in refs(f.get('Group Link')):
            if name: s.setdefault(str(int(g, 16)), {})[name.strip()] = flags
    k = upkeep[side] = {}
    for x in json.load(open((van if side == 'V' else cfg['site'] + '/Data/EN') + '/Spells.json', encoding='utf-8-sig')):
        r = hexid(x['resid'])
        if r not in game.raw or value(fields(game.node(r)).get('Is Unit Enchantment')) != 'true': continue
        found = [dict(resources(fields(game.node(i)).get('Upkeep'))) for u in unit_upgrades(game, r)
                 for _, i in refs(fields(game.node(u)).get('Upkeep Link')) if i in game.raw]
        if found: k[str(x['resid'])] = found[0]
    figs = figures[side] = {}
    for u in json.load(open((van if side == 'V' else cfg['site'] + '/Data/EN') + '/Units.json', encoding='utf-8-sig')):
        rid = hexid(u['resid'])
        if rid not in game.raw: continue
        link = refs(fields(fields(game.node(rid)).get('Figure Settings')).get('Formation Link'))
        figs[str(u['resid'])] = 1 if not link else unitextras.positions(game, link[0][1]) if link[0][1] in game.raw else None
    if side == 'V':
        with tempfile.TemporaryDirectory() as site:
            os.makedirs(site + '/Data/EN')
            for f in ('Units', 'Abilities'): shutil.copy(f'{van}/{f}.json', site + '/Data/EN')
            save('affinity', affinityattacks.build(game, texts, site))
def told_of(vals):
    """[vanilla, mod, vanilla, mod...] of the values of a row, None when none of them differs any more"""
    told = []
    for r, path in vals:
        (a, da), (b, db) = (at(games[k], r, path) for k in 'VM')
        told += [a if a is not None else db, b if b is not None else da]
    return told if any(told[i] != told[i + 1] for i in range(0, len(told), 2)) else None
hidden, hidden_abilities, radius = {}, {}, {}
for n, (vals, say) in HIDDEN_ABILITIES.items():
    told = told_of(vals)
    if told: hidden_abilities[snake(n)] = say.format(*(AP.get(t, t) for t in told))
    else: print('  no longer different:', n)
tooltips_ = json.load(open(cfg['site'] + '/Data/EN/concept_tooltips.json', encoding='utf-8-sig'))
tags = {value(fields(games['M'].node(r)).get('DataStoreTag')) for r in games['M'].raw if r not in games['V'].raw}
passives = sorted(t for t in tags if t and 'GLOBAL.PROPERTIES.' + t in tooltips_)
for x in json.load(open(cfg['site'] + '/Data/EN/Spells.json', encoding='utf-8-sig')):
    n = x['name'].strip()
    if n in HIDDEN:
        told = told_of(HIDDEN[n][0])
        if told: hidden[str(x['resid'])] = HIDDEN[n][1].format(*(AP.get(t, t) for t in told))
        else: print('  no longer different:', n)
    if n in RADIUS: radius[str(x['resid'])] = int(at(games['M'], RADIUS[n], 'Area/field_1')[0])
dump = lambda side, f: json.load(open((van if side == 'V' else cfg['site'] + '/Data/EN') + f'/{f}.json', encoding='utf-8-sig'))
found = traits.build(games, side_texts, {s: dump(s, 'Traits') for s in 'VM'}, {s: {hexid(u['resid']): u['tier'] for u in dump(s, 'Units')} for s in 'VM'}, told_of)
behind, was = found.pop('visions_behind'), f'{HERE}/cache/visions_behind.json'
if os.path.exists(was):
    for n, x in json.load(open(was, encoding='utf-8')).items():
        if json.loads(json.dumps(behind[n])) != x: print('  the game changed this Vision, do traits.py\'s words still hold?', n)
save('visions_behind', behind); save('traits', found)
save('empire', empiretree.build(games, side_texts, {s: dump(s, 'EmpireProgression') for s in 'VM'}))
folders = {'V': van, 'M': cfg['site'] + '/Data/EN'}
T = {s: heroes.alltexts.Texts(games[s], side_texts[s]) for s in 'VM'}    # some 20 seconds, once
save('heroes', heroes.with_dumps(games, side_texts, folders, T))
save('governance', governance.with_dumps(games, side_texts, folders, T))
save('structures', structures.with_dumps(games, side_texts, folders, cfg['site'] + '/Data/GEN/CityTreeLinks.json', T))
save('shops', shops.build(games, T))
save('forge', forge.build(games, {'V': van, 'M': cfg['site'] + '/Data/EN'}, cfg['site']))
save('misc', misc.build(games, T))
save('figures', figures); save('hidden', hidden); save('hidden_abilities', hidden_abilities); save('passives', passives); save('radius', radius)
save('skills', skills); save('upkeep', upkeep)
print({s: len(v) for s, v in skills.items()}, {s: len(v) for s, v in upkeep.items()}, {s: len(v) for s, v in figures.items()})
print(*hidden.items(), *hidden_abilities.items(), passives, radius, sep='\n')
