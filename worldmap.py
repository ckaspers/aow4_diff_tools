"""The world map's infestations, landmarks and happenings for an aow4db-style website, read from the live game, with a
mod on top if one is given.

    python worldmap.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/Infestations.json, Landmarks.json and Happenings.json, and the icons missing from Icons/WorldStructures/,
Icons/CombatEnchantments/ and Icons/CosmicHappenings/. The site folder is --site, else config.json's "site"; the mod is
--acp, else the first .acp in the Mods folder.

An infestation's picture is its den's 3D model, rendered by modelpic.py into Icons/StructurePics (under upstream's
name for it); a landmark's and a happening's are found through upstream's lists (Data/GEN/WorldStructures.json,
CosmicHappenings.json), whose text ids are the game's, else the game's own (a happening's scene).

    infestations  key, name, tier, dlc, water, description, lore, picture, reward {resource, tier}, size {start, max,
                  growth}, pools [{label, units, others, happening, picture}]: a pool per variant (a Mistwalker Camp per
                  season), and one per copy a quest or a happening places with other units, named by it (a Lost
                  Soul's Small Monster Den, "The Blighted Village"; Fiendish Takeover's Ritual Circle, whose
                  happening is its tab on the site, "Intrigue")
    landmarks     key, name, dlc, lore, adjacent, city (the texts for adjacent provinces and for a city with enough of
                  them), enchantments {name, description, icon}, units (ids in Units.json), picture, icon
    happenings    key, name, group (Minor, Major, Intrigue, RealmTrait, Special, Oceanic: happening_group), category (a
                  Cosmic one's flavour, "Weather"; an Oceanic one's Minor or Major; a RealmTrait one's realm trait,
                  "Legends of Myrrida"), dlc,
                  sub, description, duration (turns, None when play decides), warning (turns of foreshadowing), image, icon,
                  story {text, options}; its events [{label, text, options [{text, costs, rewards, units, spells}]}]
                  and units (all its options let cities draft). An option's spells are the ids (Spells.json's, else the
                  name's key, as spells.py) of the spells it gives all the unlock properties of (Rays of Winter's Call
                  Arctic Blizzards, Light of the Depths' Glittering Waters); a variable the event's script names is
                  in its texts as the game fills it (Rays of Winter's EventEnchantment, "Arctic Blizzards")
"""
import argparse, collections, datetime, json, os, re, struct, sys

import aow4diff, alltexts, bc7, clbicons, modelpic, script, tmlicons, tooltips
from ancientwonders import Effects, GameIcons, Story, WORDS, bare, text_of as aw_text, tree, unit_pools
from citytree import Game, fields, refs, names, value, tags, msgid, hexid, units_needing

TIERS = ('Bronze', 'Silver', 'Gold')
VARIANT = re.compile(r' - (Spring|Summer|Autumn|Winter) - ')
# TSpawner fields the decoder leaves out at their defaults (schema_db.json)
START_DEFAULT, MAX_DEFAULT, GROWTH_DEFAULT = 2, 6, 8
REWARD = re.compile(r'Spawner - (.+?) \+ ')
UNCHECKED = re.compile(r'(?:<br>)*If left unchecked, they will grow in strength, expand their territory,? and send out invasion armies\.\s*', re.I)

# the game's happening tags (Happenings_Core.rpk's tag books, Flavor and Scope): a happening the random draw picks carries
# its family and scope itself, an Intrigue happening its type does
COSMIC = 'HappeningFlavorType.CosmicHappening.'
OCEANIC = 'DLC11_Events.OceanicHappenings.'
INTRIGUE = 'HappeningFlavorType.IntrigueHappening'
MAJOR = 'HappeningScopeType.Happening.MajorHappening'
# the handcrafted regions' happening type, "Region Happenings" (its Type Name's text id): Colonnade Garden's, Mount
# Godkeep's... The maintainer has never met them in play (2026-12-24), so they are left out
REGION_TYPE = 'HAPPENINGS@TYPE@TSR@NAME'
# a happening the game makes of an event alone, and the icon it has for it, which nothing links: the Chaos Vision of
# Ruin's Age of War. Its quest's closing event gives the age's effects itself (Desolations of War: Outro Event), where
# Age of Magic's and Age of Death's start a happening (the maintainer, 2026-12-24: add a card for it)
EVENT_HAPPENINGS = {'0000048F000003F1': '000004C000000CC3'}    # Vision of Ruin - Age of War - Happening - Icon
# a story realm's scripts, by their pack
STORY_SCRIPT = re.compile(r'/Realm_Scripts/')
# the groups whose happenings show their kind's icon, one file for all (Cosmic Constellation - Icon: Sign of the
# Huntress, Starry-eyed Enlightenment...; Oceanic Minor Happening- Icon: all the Oceanic ones); the others have their own
KIND_ICON_GROUPS = ('Minor', 'Major', 'Oceanic')
# play's values in general words
PLAY = {'IntriguePreviousRuler': 'the former ruler', 'IntrigueVictimPlayer': 'the targeted ruler', 'IntrigueVictimPlayerRace': 'people',
        'IntrigueVictimPlayerLeader': 'the new ruler',
        'IntrigueVictimPlayer.Title': 'ruler', 'IntrigueNewRuler': 'the new ruler', 'REALM_NAME': 'this realm', 'IntrigueUsurper': 'the usurper'}
# a variable's name reads as the unit it holds ("Balor Unit")
UNIT_WORD = re.compile(r'(<eventColor>[^<]*?) Unit(</eventColor>)')


def dlc_of(game, rid):
    dlc = game.pack[rid].split('/')[0]
    return dlc.upper() if dlc not in ('Title', 'MOD') else None


def icon_libraries(game):
    """the libraries GameIcons reads: the gameplay icons' (GAMEPLAY_ICONS_*), and those the happenings' icons are in
    (the Cosmic kinds', QuestIcon_CosmicConstellation..., are in INTERFACEASSETS_ELDRITCHREALMS)"""
    libs = {'GAMEPLAY_ICONS'}
    for rid in game.of_class('TScriptedWorldCrisisResource'):
        link = refs(fields(game.node(rid)).get('Icon - Default'))
        m = tmlicons.TXA.search(game.raw[link[0][1]]) if link and link[0][1] in game.raw else None
        if m: libs.add(m.group(1).decode())
    return tuple(sorted(libs))


def key_of(name):
    return re.sub(r'[^a-z0-9]+', '_', re.sub(r'<[^>]+>', '', name).lower().replace("'", '')).strip('_')


def text_of(T, rid, field):
    """a resource's text, played values worded; a concept's plural the game wrote without its colon ("<<m{...}>>")"""
    t = aw_text(T, rid, field)
    t = re.sub(r'\bm(\[hyperlink,[^\]]+\])(.*?)(\[/hyperlink\])', lambda m: m.group(1) + alltexts.plural(m.group(2)) + m.group(3), t)
    for k, v in PLAY.items(): t = t.replace('<eventColor>%s</eventColor>' % k, '<eventColor>%s</eventColor>' % v)
    # a concept whose name has a hyphen isn't taken for one
    t = t.replace('<eventColor>GLOBAL.PactOfVassalageLvl-1Concept.Hyperlink</eventColor>', '[hyperlink,GLOBAL.PactOfVassalageLvl-1Concept]Tributary[/hyperlink]')
    # a played value at the start of the text
    return re.sub(r'^(<eventColor>)([a-z])', lambda m: m.group(1) + m.group(2).upper(), t)


def entries(game, rid):
    f = fields(game.node(rid))
    return {value(fields(e).get('List')): fields(e) for e in (f['Entries'][1] if f.get('Entries') and f['Entries'][0] == 'l' else [])}


def pictures(site):
    """upstream's picture for a text id"""
    out = {}
    for e in json.load(open(os.path.join(site, 'Data', 'GEN', 'WorldStructures.json'), encoding='utf-8-sig')):
        if e.get('extraLookup'): out[e['extraLookup']] = e['id']
    return out


def placer(game, T, rid, held):
    """what puts a den the map generator doesn't place on the map, as the game names it: the happening its holders lead
    up to (Fiendish Takeover's Ritual Circle, the Colonnade Garden region's Dragon's Lair), else the quest that asks to
    destroy it, by the title of the event that gives it (a Lost Soul's Small Monster Den: "The Blighted Village").
    (name, whether it is a happening's); None for a story realm's (the Umbral Nest Eldritch Realms' second story realm
    and Archon Prophecy's second place, which leaves a Beacon of Light), ('', False) when nothing is found"""
    from inplay import STORY_PACK
    from spells import holders    # spells.py imports this module
    seen, level = {rid}, [rid]
    for _ in range(6):
        up = holders(game, set(level))
        level = [h for x in level for h in sorted(up.get(x, ())) if h not in seen and not seen.add(h)
                 and not game.cls(h).startswith(('TFX', 'TGCM'))]    # a chance match of the id's bytes in a picture
        crisis = [h for h in level if game.cls(h) == 'TScriptedWorldCrisisResource']
        if crisis:
            if STORY_PACK.search(game.pack[crisis[0]]): return None
            return alltexts.plain_name(text_of(T, crisis[0], 'Name')), True
        if not level: break
    for o in sorted(held.get(rid, ())):
        if game.cls(o) != 'TQuestObjectiveDestroySpawnerBaseSettings': continue
        for q in sorted(holders(game, {o}).get(o, ())):
            if STORY_PACK.search(game.pack[q]): continue
            for n, ev in refs(fields(game.node(q)).get('Intro event')):
                if ev not in game.raw: continue
                title = T.T.get(msgid(fields(fields(game.node(ev)).get('Text [Title]')).get('DEFAULT')) or '', '')
                if title: return alltexts.plain_name(title), False
    return '', False


def infestations(game, T, texts, site, warn):
    """the dens, a card per name. The one the map generator places (an RMG structure definition in a primary structure
    pick list) is the card; one a quest or a happening places under the same name, with other units (a Lost Soul's,
    Fiendish Takeover's, a handcrafted region's), adds them as a pool named by what places it (placer); one with the
    same units adds nothing. A city's ruins (Vision of Promise's guarded City Ruins, which the Prophecy card has with
    their defenders) are no den, nor is one with no tier (the Unholy Procession, whose Lost Souls quest is
    deprecated). A card's picture is its den's model, rendered by modelpic.py (infestation_pictures())"""
    from spells import holders    # spells.py imports this module
    pools, others = unit_pools(game, texts)
    picture_of = pictures(site)
    dens = []
    for rid in game.of_class('TStructureR'):
        req = names(fields(game.node(rid)).get('Requisites'))
        if 'Infestation Spawner Requisite' in req and 'City Structure Requisite' not in req: dens.append(rid)
    held = holders(game, set(dens))
    defs = {h for r in dens for h in held.get(r, ()) if game.cls(h) == 'TRMGStructureDefinition'}
    lists = holders(game, defs)
    mapped = {r for r in dens for d in held.get(r, ()) if d in defs
              if any(game.cls(p) == 'TRMGPrimaryStructurePickListR' for p in lists.get(d, ()))}
    dens.sort(key=lambda r: r not in mapped)
    got, cats, den_of = {}, {}, {}      # den_of: a card's or pool's den, by id()
    for rid in dens:
        f = fields(game.node(rid))
        name_id = msgid(f.get('Screen Name'))
        ent = entries(game, rid)
        tier = re.search(r'@(BRONZE|SILVER|GOLD)$', msgid(f.get('Type Descriptor')) or '')
        if not tier:
            if rid in mapped: warn.append('%s: no tier' % game.name(rid))
            continue
        name = alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        spawn, inf = ent.get('UNITSPAWNER', {}), ent.get('INFESTATION', {})
        cat = value(spawn.get('UnitPoolCategory')) or ''
        if cat in cats.get(name, ()): continue
        variant = VARIANT.search(game.name(rid))
        label, happening = variant.group(1) if variant else '', False
        if name in got and rid not in mapped:
            found = placer(game, T, rid, held)
            if found is None: continue
            label, happening = found
            if not label:
                warn.append('%s: nothing names what places %s' % (name, game.name(rid)))
                continue
        pool = {'label': label, 'units': pools.get(cat, []), 'others': others.get(cat, [])}
        if happening: pool['happening'] = True    # its tab, if the site lists it: main()
        if not pool['units'] and not pool['others']: warn.append('%s: no units in %s' % (name, cat))
        cats.setdefault(name, set()).add(cat)
        den_of[id(pool)] = rid
        if name in got:
            got[name]['pools'].append(pool)
            continue
        reward = REWARD.search((names(ent.get('REWARD', {}).get('Rewards Link')) or [''])[0])
        rtier = re.search(r'\d', value(ent.get('REWARD', {}).get('Reward Tier')) or '')
        # the picture's name: upstream's (bandit_spawner), else the den's DataStoreTag (spawning_shoal), else the card's key
        picture = picture_of.get(re.sub(r'@NAME$', '', name_id or '')) or (value(f.get('DataStoreTag')) or '').lower() or key_of(name)
        number = lambda field, default: int(value(inf.get(field)) or default)
        got[name] = {'key': key_of(name), 'name': name, 'tier': TIERS[('BRONZE', 'SILVER', 'GOLD').index(tier.group(1))],
                     'dlc': dlc_of(game, rid), 'water': 'Water Infestation Spawner Requisite' in names(f.get('Requisites')),
                     'description': UNCHECKED.sub('', text_of(T, rid, 'Screen Description')),
                     'lore': text_of(T, rid, 'Screen Lore Description'), 'picture': picture,
                     'reward': {'resource': reward.group(1) if reward else None, 'tier': int(rtier.group()) if rtier else None},
                     'size': {'start': number('Starting Sectors', START_DEFAULT), 'max': number('Max Size', MAX_DEFAULT),
                              'growth': number('Growth Speed', GROWTH_DEFAULT)},
                     'pools': [pool]}
        den_of[id(got[name])] = rid
    infestation_pictures(game, got.values(), den_of, site, warn)
    return sorted(got.values(), key=lambda e: (TIERS.index(e['tier']), e['name']))


def infestation_pictures(game, cards, den_of, site, warn):
    """each card's picture (Icons/StructurePics/PICTURE.png), its den's model rendered by modelpic.py (re-rendered when
    modelpic.py, a library it draws from or a file the den was read from is newer: modelpic.write); a den in the sea
    stands in it. When a pool's den has other meshes than the card's (a Mistwalker Camp's seasons), each pool has its picture
    too: the card's for the card's den's, else PICTURE_LABEL (mistwalker_camp_summer)"""
    libs = modelpic.Libraries(game.dir)
    out = lambda name: os.path.join(site, 'Icons', 'StructurePics', name + '.png')
    # a den's look is its meshes: a Lost Soul's Small Monster Den, its dirt patch less turned, is the card's
    look = lambda parts: [(p['name'], p['material']) for p in parts if ']MESH\\' in p['name']]
    for e in cards:
        parts = modelpic.structure(game, libs, den_of[id(e)], e['water'])
        if not parts:
            warn.append('%s: nothing to draw of its den' % e['name'])
            e['picture'] = None
            continue
        modelpic.write(parts, out(e['picture']), sea=e['water'])
        seen = [(p, modelpic.structure(game, libs, den_of[id(p)], e['water'])) for p in e['pools']]
        if all(not other or look(other) == look(parts) for p, other in seen): continue
        for p, other in seen:
            if not other: continue
            p['picture'] = e['picture'] if look(other) == look(parts) else e['picture'] + '_' + key_of(p['label'])
            modelpic.write(other, out(p['picture']), sea=e['water'])


def landmarks(game, T, icons, site, warn):
    unit_of = {hexid(u['resid']): u for u in json.load(open(os.path.join(site, 'Data', 'EN', 'Units.json'), encoding='utf-8-sig'))}
    needed_by = {}
    for r in game.of_class('TBaseUnitR'):
        if r not in unit_of: continue
        for n, i in refs(fields(game.node(r)).get('Required Structure Properties')): needed_by.setdefault(i, []).append(unit_of[r])
    picture_of = pictures(site)
    ench_dir, icon_dir = os.path.join(site, 'Icons', 'CombatEnchantments'), os.path.join(site, 'Icons', 'WorldStructures')
    # a landmark a story realm's script names is the realm's, not a map's: the Leviathan's Eyes, Tail and Tentacles, which
    # only Secrets of the Archmages' first story realm wakes (its Leviathan Happening). Every landmark has a random map
    # definition, so that tells nothing
    from spells import holders    # spells.py imports this module
    marks = [rid for rid in game.of_class('TStructureR') if game.name(rid).endswith('- Landmark')]
    held = holders(game, set(marks))
    got = {}
    for rid in marks:
        if any(STORY_SCRIPT.search(game.pack.get(h) or '') for h in held.get(rid, ())): continue
        f = fields(game.node(rid))
        name = alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        if name in got: continue    # the Ancient Dragon Hoard's underground copy
        giver = entries(game, rid).get('STRUCTUREPROPERTYGIVER', {})
        props = refs(giver.get('Sector Properties')) + refs(giver.get('Adjacent Sector Properties'))
        enchantments, units = {}, {}
        for n, i in props:
            if i not in game.raw: continue
            pf = fields(game.node(i))
            if game.cls(i).startswith('TCombat') and msgid(pf.get('Screen Name')) and msgid(pf.get('Description')):
                ename = alltexts.plain_name(text_of(T, i, 'Screen Name'))
                enchantments.setdefault(ename, {'name': ename, 'description': text_of(T, i, 'Description'),
                                                'icon': icons.write(refs(pf.get('Icon Link')), ench_dir, key_of(ename))})
            if game.cls(i) == 'TSectorThresholdColonyProperty':
                for p, j in refs(pf.get('Structure Properties')) + refs(pf.get('Colony Properties')):
                    for u in needed_by.get(j, []): units[u['id']] = u
        # "Provinces adjacent to this Landmark gain: ... A City with 3 Provinces ... gains: ..."
        text = text_of(T, rid, 'Screen Description')
        parts = re.split(r'(?<=</bulletlist>)(?:<br>)*(?=A \[hyperlink,GLOBAL\.CityConcept\])', text, maxsplit=1)
        if len(parts) < 2: warn.append('%s: no city part in its text' % name)
        picture = picture_of.get(re.sub(r'@NAME$', '', msgid(f.get('Screen Name')) or ''))
        # the realm-generated Chained Hellion is the story's Perishing Archnemesis to look at
        tag = (value(f.get('DataStoreTag')) or '').lower()
        if not picture and os.path.exists(os.path.join(site, 'Icons', 'StructurePics', tag + '.png')): picture = tag
        icon = icons.write(refs(f.get('Icon')), icon_dir, 'landmark_' + key_of(name))
        if not picture and not icon: warn.append('%s: no picture or icon' % name)
        got[name] = {'key': key_of(name), 'name': name, 'dlc': dlc_of(game, rid), 'lore': text_of(T, rid, 'Screen Lore Description'),
                     'adjacent': parts[0], 'city': parts[1] if len(parts) > 1 else '', 'enchantments': list(enchantments.values()),
                     'units': [u['id'] for u in sorted(units.values(), key=lambda u: int(u['tier']))], 'picture': picture, 'icon': icon}
    return sorted(got.values(), key=lambda e: e['name'])


# a happening's story events by the end of their name ("Minor Happening (Cosmic) - Astral Eclipse - Intro", "Blood Moon -
# Intro Event"); DEPRECATED ones are left out
EVENT_LABEL = {'Prelude': 'Prelude', 'Foreshadow': 'Foreshadowing', 'Foreshadowing': 'Foreshadowing', 'Intro': 'Beginning',
               'Triggering': 'Beginning', 'Warning': 'Warning', 'Outro': 'End', 'Aftermath': 'End',
               '1st Prize': "The winner's prize", 'Participation Prize': "The others' prize"}


def happening_starters(game):
    """what names each happening in its raw data, as a script starts one and a script's links aren't decoded; once a game"""
    if not hasattr(game, 'happening_starters'):
        from spells import holders    # spells.py imports this module
        game.happening_starters = holders(game, set(game.of_class('TScriptedWorldCrisisResource')))
    return game.happening_starters


def quest_openings(game):
    """each quest's closing event to its opening one (a TQuestResource's Outro event and Intro event); once a game"""
    if not hasattr(game, 'quest_openings'):
        game.quest_openings = {}
        for q in game.of_class('TQuestResource'):
            f = fields(game.node(q))
            outro, intro = refs(f.get('Outro event')), refs(f.get('Intro event'))
            if outro and intro and intro[0][1] in game.raw: game.quest_openings.setdefault(outro[0][1], intro[0][1])
    return game.quest_openings


def opening_tags(game, events):
    """the Story tags of the opening events of the quests these events close: a happening a quest's end starts shows no
    picture of its own, the quest's opening shows one (the Visions of Ruin's ages: Desolations of Magic, of War and of
    Death, whose intro events are Modularity_ArchonPropecy.VisionsOfRuin, the bottom half of DLC7_Prophecy_Event_1)"""
    opened = quest_openings(game)
    return [t for e in sorted(events) if e in opened for t in tags(fields(game.node(opened[e])).get('Story tags'))]


def happening_tab(h):
    """a Happenings.json happening's tab on the Happenings page (CosmicHappenings.html, the Oceanic ones' too since 2026-12-24,
    the maintainer: one Happenings page): an Oceanic one's OceanicMinor or OceanicMajor, any other's its group"""
    return 'Oceanic' + h['category'] if h['group'] == 'Oceanic' else h['group']


def realm_trait_packs(game):
    """the pack each realm trait a player can pick turns on (its field_3, a file name), to the trait: a bundle's part to
    the bundle (Legends of Myrrida's three sets, each its regions' pack); not a deprecated trait's, whose packs a world
    setting turns on now (the Fey Invasion's, Toll of Seasons; the intrigues'), nor a story realm's; once a game"""
    if not hasattr(game, 'realm_trait_packs'):
        from inplay import STORY_PACK
        traits = set(game.of_class('TPlayerEmpireWorldTraitR'))
        bundle = {i: r for r in traits for n, i in alltexts.all_refs(fields(game.node(r)).get('field_5')) if i in traits}
        game.realm_trait_packs = {}
        for rid in sorted(traits):
            f = fields(game.node(rid))
            pack = value(f.get('field_3'))
            if not pack or value(f.get('Is Deprecated')) == 'true' or STORY_PACK.search(game.pack[rid]): continue
            game.realm_trait_packs.setdefault(pack.lower(), bundle.get(rid, rid))
    return game.realm_trait_packs


def ids_in(raw, ids):
    """which of the ids raw data holds, as a script's links aren't decoded (an id is written low half first)"""
    by_high = collections.defaultdict(dict)
    for i in ids: by_high[struct.pack('<I', int(i[:8], 16))][struct.pack('<I', int(i[8:], 16))] = i
    found = set()
    for high, lows in by_high.items():
        at = raw.find(high, 4)
        while at != -1:
            if raw[at - 4:at] in lows: found.add(lows[raw[at - 4:at]])
            at = raw.find(high, at + 1)
    return found


def realm_trait_of(game, starters):
    """the realm trait a happening comes with: the one turning on the pack of what starts it (Warped Seasons', Echoes of
    The Fracturing's Devouring Winds), else the pack of what gives a player property that names: the Giant Kings'
    finishers, filed with no trait and started when a player completes an artifact set, whose bonus is in its realm
    trait's pack (Thagnokar's Heir, Return of the Kjörnoe, The Last Legion: Legends of Myrrida's sets; The Cosmic Conclave:
    Crystal Dwelling's Crystalline Knowledge, Eternal)"""
    from spells import holders    # spells.py imports this module
    packs = realm_trait_packs(game)
    pack = lambda r: os.path.basename(game.pack[r]).lower()
    trait = next((packs[pack(s)] for s in sorted(starters) if pack(s) in packs), None)
    if trait: return trait
    if not hasattr(game, 'side_properties'): game.side_properties = set(game.of_class('TSideProperty'))
    named = set().union(*(ids_in(game.raw[s], game.side_properties) for s in starters)) if starters else set()
    givers = holders(game, named) if named else {}
    return next((packs[pack(g)] for p in sorted(named) for g in sorted(givers.get(p, ())) if pack(g) in packs), None)


def happening_group(game, rid):
    """(group, category) of a TScriptedWorldCrisisResource as Happenings.json has it, by the game's happening tags (2026-12-24,
    in place of rules by its name and its type's):
      Minor, Major  one the random draw can pick (not ManualOnly) tagged Cosmic itself, its scope its Minor or Major tag
                    and its category its flavour's words: CosmicWeatherHappening "Weather", ChainEnderHappening "Chain Ender"
      Oceanic       one it can pick tagged Oceanic itself, its category its scope: The Nevermoor's type, icon and crisis
                    type are the Minor ones', its tags Major
      Intrigue      one whose type is tagged Intrigue (the Intrigue Happenings world setting starts them from its list)
      RealmTrait    one a realm trait starts (realm_trait_of), its category the trait's id, which happenings() names
                    (the maintainer, 2026-12-24: "perhaps we should make a separate tab for Realm Traits"): Warped
                    Seasons, The Devouring Winds, and the Giant Kings' artifact sets' Thagnokar's Heir, The Last Legion,
                    Return of the Kjörnoe and The Cosmic Conclave
      Special       any other that something not a story realm's starts (happening_starters): the Visions of Ruin's ages
                    (their quests' closing events; their own tags are empty, their type the Cosmic Weather one, as Age
                    of Magic is a copy of Solar Winds), Blood Moon (the Blood Moon Ritual's effect), Toll of Seasons (the
                    world setting of its name; its realm trait, the Fey Invasion, is deprecated)
    None for a handcrafted region's (REGION_TYPE), and for one nothing starts (Toll of Seasons' manager: the realm
    trait's copy is listed) or only a story realm (inplay's STORY_PACK: Archon Prophecy's Rings of Emnora, the Secrets of
    the Archmages' checkpoints, which are tagged Cosmic Constellation, and its Leviathan)"""
    from inplay import STORY_PACK
    f = fields(game.node(rid))
    own = tags(f.get('Tags'))
    drawn = value(f.get('ManualOnly')) != 'true'
    scope = 'Major' if MAJOR in own else 'Minor'
    flavour = next((t[len(COSMIC):] for t in own if t.startswith(COSMIC)), None)
    if drawn and flavour:
        words = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', re.sub(r'^Cosmic|Happening$', '', flavour))
        return scope, words
    if drawn and any(t.startswith(OCEANIC) for t in own): return 'Oceanic', scope
    kind = refs(f.get('EventTypeLink'))
    if kind and kind[0][1] in game.raw and INTRIGUE in tags(fields(game.node(kind[0][1])).get('Tags')): return 'Intrigue', ''
    crisis = refs(f.get('CrisisTypeLink'))
    if crisis and crisis[0][1] in game.raw and msgid(fields(game.node(crisis[0][1])).get('Type Name')) == REGION_TYPE: return None, ''
    starters = [s for s in happening_starters(game).get(rid, ()) if not STORY_PACK.search(game.pack[s])]
    if not starters: return None, ''
    trait = realm_trait_of(game, starters)
    return ('RealmTrait', trait) if trait else ('Special', '')


def event_happening(game, T, icons, folder, ev, icon):
    """a Special happening made of an event alone (EVENT_HAPPENINGS): the event's title, its header for the sub-header,
    the lines its script shows for the description (prophecies.py's predictions, filled with the values it passes: the
    Age of War's "earn Experience 50% faster"), and the icon given"""
    from prophecies import EVENT_KEYS, predictions, title_of
    if ev not in game.raw: return None
    f = fields(game.node(ev))
    name = T.T.get(title_of(game, ev) or '')
    if not name: return None
    header = msgid(fields(f.get('Text [Body Header]')).get('DEFAULT')) if f.get('Text [Body Header]') else None

    def filled(mid, values=()):
        keys = [k for k in re.findall(r'\{(\w+)\}', T.T[mid]) if k not in EVENT_KEYS]
        s = T.fill(T.T[mid], {'{%s}' % k: str(v) for k, v in zip(keys, values)}, mid)
        return alltexts.site_markup(s).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')
    lines = [filled(mid, values) for mid, values in predictions(game.node(ev)) if mid in T.T]
    link = [(game.name(icon), icon)] if icon in game.raw else []
    return {'key': key_of(name), 'name': name, 'group': 'Special', 'category': '', 'dlc': dlc_of(game, ev),
            'sub': filled(header) if header in T.T else '',
            'description': '<bulletlist>' + ''.join('<bullet>%s</bullet>' % l for l in lines) + '</bulletlist>' if lines else '',
            'duration': None, 'warning': None, 'image': None,
            'icon': icons.write(link, folder, 'icon_' + key_of(name)) if link else None, 'events': [], 'units': []}


def schedule(game, rid):
    """a happening's Scheduled Events entries"""
    entries = fields(fields(game.node(rid)).get('Scheduled Events')).get('Entries')
    return [fields(e) for e in (entries[1] if entries and entries[0] == 'l' else [])]


def story_events(game, rid, rows, follow=False):
    """a happening's events: those its schedule shows, each once, and with follow (the Oceanic ones) those they or it hand
    on to (the prizes), found in its own pack by their id in the raw data, as a script's links aren't decoded; the Cosmic
    ones share a pack, where a chance match would bring in another's"""
    own = [e for e in game.of_class('TStoryEventResource') if game.pack[e] == game.pack[rid] and 'DEPRECATED' not in game.name(e)]
    def linked(x):
        raw = game.raw[x]
        return [e for e in own if e != x and struct.pack('<II', int(e[8:], 16), int(e[:8], 16)) in raw]
    evs = list(dict.fromkeys(i for r in rows for n, i in refs(r.get('Story Events')) if i in game.raw and 'DEPRECATED' not in game.name(i)))
    if follow:
        for x in [rid] + list(evs): evs += [e for e in linked(x) if e not in evs]
    return evs


def spell_unlocks(game, T, site):
    """each spell's unlock properties, all of which it needs, and its id: Spells.json's, else its name's key (as spells.py)"""
    from spells import SPELL_CLASSES
    dump = {hexid(s['resid']): s['id'] for s in json.load(open(os.path.join(site, 'Data', 'EN', 'Spells.json'), encoding='utf-8-sig'))}
    out = []
    for c in SPELL_CLASSES:
        for r in game.of_class(c):
            need = {i for n, i in refs(fields(game.node(r)).get('Required Unlock Side Properties'))}
            if need: out.append((need, dump.get(r) or key_of(alltexts.plain_name(aw_text(T, r, 'Screen Name')))))
    return out


def event_words(game, T, ev):
    """what an event's script puts in its variables, as the game fills them in its texts: a Create statement's text (Rays
    of Winter's EventEnchantment, "Arctic Blizzards") or a resource's name, as an Ancient Wonder's story ("made"). Not a
    resource with none: Invading Sylviculture's EventEnchantment is a world effect, which has none"""
    out = {}
    for n in tree(fields(game.node(ev)).get('Script')):
        if n[0] != 'o' or n[1] != 'TTriggerData' or script.names(n)[2] != 'Create': continue
        var, thing = None, None
        for x in tree(n):
            if x[0] != 'o': continue
            fx = fields(x)
            if x[1] == 'TTriggerDataVariableNamePreset': var = var or value(fx.get('Count'))
            elif x[1] == 'TTriggerDataLocalizedStringLink' and not thing:
                thing = alltexts.plain_name(T.T.get(msgid(fx.get('StringLink')) or '', ''))
            elif fx.get('ResourceLink') is not None and fx['ResourceLink'][0] == 'o' and not thing:
                i = value(fields(fx['ResourceLink']).get('ID'))
                if i in game.raw: thing = alltexts.plain_name(aw_text(T, i, 'Screen Name'))
        if var and thing: out.setdefault(var, thing)
    return out


def happening_events(game, T, rid, rows, needed_by, unlocks, warn, follow=False):
    """a happening's story: its events (story_events), each with its options' costs, rewards, the units the properties
    it adds let cities draft (Mating Season's Feed the Spawning Shoals: Nimu, Seamare...) and the spells they unlock
    (spell_unlocks)"""
    evs = story_events(game, rid, rows, follow)
    # an event the labels don't know is labelled by its turn in the schedule (the Giant Kings' artifact sets' Invasion
    # Start, The Cosmic Conclave's Main and Betrayal events: "After 3 Turns"); one at the start is the Beginning
    turn_of = {i: value(r.get('Turn')) for r in rows for n, i in refs(r.get('Story Events'))}
    out, all_units = [], []
    for ev in evs:
        label = EVENT_LABEL.get(re.sub(r' Event$', '', game.name(ev).split(' - ')[-1].strip()))
        if not label and ev in turn_of:
            turn = int(turn_of[ev] or 0)
            label = 'After %d Turn%s' % (turn, 's' if turn > 1 else '') if turn else 'Beginning'
        if not label:
            warn.append('%s: an event with no label' % game.name(ev))
            continue
        # what the event's script names is what the game shows, as a story's fixed units: not marked, nor its plural
        words = event_words(game, T, ev)
        S = Story(T, 'this realm', words, [*words.values(), *map(alltexts.plural, words.values())])
        f = fields(game.node(ev))
        text = [t for t in (S.text(f[k]) for k in ('Text [Body Header]', 'Text [Body Lore]', 'Text [Body Footer]') if f.get(k)) if t]
        buttons = fields(f.get('Buttons')).get('List') if f.get('Buttons') else None
        options = []
        for b in (buttons[1] if buttons and buttons[0] == 'l' else []):
            bf = fields(b)
            E = Effects(game)
            E.block(fields(bf.get('Script')).get('Actions'))
            units = list(dict.fromkeys(u['id'] for i in E.adds for u in sorted(needed_by.get(i, []), key=lambda u: int(u['tier']))))
            all_units += units
            spells = list(dict.fromkeys(sid for need, sid in unlocks if need <= set(E.adds)))
            options.append({'text': UNIT_WORD.sub(r'\1\2', S.text(bf['Text Button'])), 'costs': E.costs, 'rewards': E.rewards, 'units': units,
                            'spells': spells})
        if text or options: out.append({'label': label, 'text': [UNIT_WORD.sub(r'\1\2', t) for t in text], 'options': options})
    return out, list(dict.fromkeys(all_units))


# a happening's picture the game has but no resource links: Warped Seasons' own (its events show none; a story realm's
# Warped Seasons event shows DLC10_Event_WarpedSeasons)
# a happening whose own events show no picture, and the event that introduces it, which shows one: The Devouring Winds and
# Echoes of the Fracturing's Crisis Intro ("Echoes of the Fracturing: Devouring Winds"), which the data ties to it only by
# their realm trait, both started when a game begins (the maintainer, 2026-12-24: add the intro picture)
INTRO_EVENTS = {'0000049300001197': '000004C800000364'}    # Fracturing Winds - Scripted World Crisis: ... - Event - Crisis Intro
UNLINKED_PICTURES = {'Warped Seasons': ('INTERFACEASSETS_SECRETSOFTHEARCHMAGES', 'Happening_WarpedSeasons_[DIFF_DXT1].png')}
# a stand-in picture, by theme, for a happening the game shows none for: its events' scenes are built in play, a figure
# before the backdrop of the place, and the only picture its tags name is a plain one in an affinity's colour (Modifier
# Set: Chaos, a nebula with nothing in it, which PICTURE doesn't read) or none (the maintainer, 2026-12-24: "Let's add
# all 4. We can use 2d, 3a and 4b", "Can we also find pictures for the Intrigue Events?"): (library, file, top, as
# scene_picture: the half of a 2048 texture of two pictures, else None). The Giant Kings' finishers from their own DLC's
# event art; the intrigues (Ways of War, which has no event art of its own) a picture of the one who takes the throne,
# or of the plot
STAND_IN_PICTURES = {
    'The Cosmic Conclave': ('INTERFACEASSETS_GIANTKINGS', 'DLC06_Dwelling_[DIFF_DXT1].png', 0.0),     # the Crystal Dwelling's event backdrop
    "Thagnokar's Heir": ('INTERFACEASSETS_GIANTKINGS', 'DLC06_WonderGiantsThrone_[DIFF_DXT1].png', 0.5),     # the Giant's Throne, explored
    'The Last Legion': ('INTERFACEASSETS_GIANTKINGS', 'DLC06_Events_Materium_Endailon_[DIFF_DXT1].png', 0.0),    # the underground backdrop
    'Return of the Kjörnoe': ('INTERFACEASSETS_GIANTKINGS', 'DLC06_WonderPrison_[DIFF_DXT1].png', 0.5),     # the Lava Prison, explored
    'Dawn of Calamity': ('LOADINGSCREENS', 'LoadingScreen_War.png', None),     # a fire dragon over an army
    'Day of Judgment': ('INTERFACEASSETS_ARCHONPROPHECY', 'DLC7_Realm2_DeBriefing_2_[DIFF_DXT1].png', None),     # a radiant figure of Order
    'Fiendish Takeover': ('INTERFACEASSETS_SECRETSOFTHEARCHMAGES', 'DLC10_Balorboss_BeastinPit[DIFF_DXT1].png', 0.0),     # a Balor (Balorboss's scene)
    'Game of Death': ('FRONTEND_SCENE', 'Realm_Dead_[DIFF_DXT1].png', None),     # a graveyard
    'Honor and Intrigue': ('FRONTEND_SCENE', 'Act2Debriefing_2_[DIFF_DXT1].png', None),     # a council at its table
    'Voice of the People': ('FRONTEND_SCENE', 'Act6Briefing_1_[DIFF_DXT1].png', None),     # a crowd under red banners
}
# a picture chosen over the one the game shows, by happening name: the Story tag whose scene modifier set's picture it
# shows instead, from any library (scene_picture). The three Ages share the Visions of Ruin's (their quests' openings
# all carry Modularity_ArchonPropecy.VisionsOfRuin), so each shows the Endailon backdrop of its quest's affinity, as the
# quest's icon names it (Desolations of Magic: Empire Arcana Affinity; of War: Chaos; of Death: Shadow) (the
# maintainer, 2026-12-25: "Use the Endailon backdrops for all three Ages.")
CHOSEN_PICTURES = {
    'Age of Magic': 'Modularity.EndailonAstral',     # Modifier Set: Endailon (Astral), a blue swirl
    'Age of War': 'Modularity.EndailonChaos',     # Endailon (Chaos), a red cloud
    'Age of Death': 'Modularity.EndailonShadow',     # Endailon (Shadow), a purple swirl
}
# a scene modifier's texture: [INTERFACEASSETS_SILVERSEAS]TX1\5, then the length and name of the file it was made from;
# the other libraries' links are [EVENTPANEL_RESOURCES]TX\5, which this leaves out: their tag sets are the plain affinity
# backdrops (Magic_Event_*), and a set's first link is often a disabled default slot's, not the picture it shows
PICTURE = re.compile(rb'\[([A-Z0-9_]+)\]TX1.\d+.\x00\x00\x00([^\x00]+?\.png)', re.S)


def scene_picture(game, r):
    """the picture a scene modifier set shows, (library, file, top), or None: its first texture switched on (a set's
    first is often a default slot switched off, Campaign_Events_Order), and where the part of it shown begins, from the
    top: the UV transform of that texture's slot (DiffuseTexture's UVTransform, DiffuseTextureB's UVTransformB, as its
    ID set names them), whose second value is 0 for the top half of a 2048 texture holding two 2:1 pictures and 0.5 for
    the bottom one (a city's backdrop at tiers 3-4 and 1-2; Visions of Promise's and Visions of Ruin's,
    DLC7_Prophecy_Event_1); top is None when it has no transform (the Cosmic and Oceanic ones', a 1024 texture of one
    picture)"""
    s = fields(fields(game.node(r)).get('Set'))
    ids = refs(s.get('Modifier IDs'))
    named = {}
    if ids and ids[0][1] in game.raw:
        listed = fields(game.node(ids[0][1])).get('ModifierIDList')
        for x in (listed[1] if listed and listed[0] == 'l' else []):
            p = fields(x).get('Property')
            named[value(fields(x).get('ID'))] = value(p[1][1]) if p and p[0] == 'l' and len(p[1]) > 1 else None
    slot, shown, uv = None, None, {}
    listed = s.get('ModifierList')
    for m in (listed[1] if listed and listed[0] == 'l' else []):
        f = fields(m)
        if value(f.get('Enabled')) == 'false': continue
        name = named.get(value(fields(f.get('ModifierIDLink')).get('ModifierIDID')))
        data = fields(f.get('Property Data'))
        link = data.get('TextureResourceLink')
        if link and link[0] == 'r' and slot is None:
            # ('r', 'Events_Endailon_ChaosShadow_[DIFF_DXT1].png', '[EVENTPANEL_RESOURCES]TX\\3')
            lib = re.match(r'\[([A-Z0-9_]+)\]', link[2] if len(link) > 2 and link[2] else '')
            slot, shown = name, (lib.group(1) if lib else None, link[1])
        constant = value(data.get('ConstantA'))
        if constant and name: uv[name] = struct.unpack('<4f', bytes.fromhex(constant[2:]))
    transform = {'DiffuseTexture': 'UVTransform', 'DiffuseTextureB': 'UVTransformB'}.get(slot)
    return shown + (uv[transform][1] if transform in uv else None,) if shown else None


class Pictures:
    """the picture an event shows, by its Story tags: a scene modifier set (TGCMModifierSet, Events_Scenes.rpk) whose
    Tag Filter names the tag sets the event's background to a texture of an interface library (Mating Season's events,
    OH_NimuMatingSeason: Happening_Oceanic_MatingSeason_[DIFF_DXT1].png in INTERFACEASSETS_SILVERSEAS). Written as a PNG
    half the texture's size (512px of 1024: the cards show 240px), once: one already on the site is kept. A 2048 texture
    holds two 2:1 pictures, one above the other, and the set shows one (scene_picture); a picture with empty rows
    (Cataclysm_FracturingWinds2's top half) is cut to what is drawn, then to a square (square), as the cards' are"""
    def __init__(self, game):
        self.libs = {tmlicons.library_name(p): p for p in clbicons.libraries(game.cfg['game'])}
        # of_tag: an interface library's picture, PICTURE's; of_any_tag: any library's, the one the set shows
        # (scene_picture), for CHOSEN_PICTURES
        self.of_tag, self.of_any_tag = {}, {}
        for r in game.of_class('TGCMModifierSet'):
            m = PICTURE.search(game.raw[r])
            shown = scene_picture(game, r)
            for t in re.findall(r"Contains '([^']+)'", str(game.node(r))):
                if m: self.of_tag.setdefault(t, (m.group(1).decode(), m.group(2).decode(), shown[2] if shown else None))
                if shown and shown[0]: self.of_any_tag.setdefault(t, shown)

    def write(self, story_tags, folder, key, unlinked=None, chosen=None):
        """the picture of chosen, a tag whose set's picture shows instead (CHOSEN_PICTURES), else of the first tag
        that has one, else unlinked: (library, file) the game has but links nowhere, or (library, file, top) a stand-in.
        A picture over 1024px (a loading screen, 3840x2160) is halved again"""
        out = os.path.join(folder, key + '.png')
        if os.path.exists(out): return key + '.png'
        unlinked = tuple(unlinked or (None, None))
        lib_name, filename, top = self.of_any_tag.get(chosen) or next((self.of_tag[t] for t in story_tags if t in self.of_tag), (unlinked + (None,))[:3])
        if lib_name not in self.libs: return None
        lib = clbicons.Library(self.libs[lib_name])
        tex = lib.texture_from(filename)
        if not tex: return None
        data, w, h = lib.pixels(tex), tex['width'], tex['height']
        if tex['format'] == bc7.BC1: rgba = bc7.decode_bc1(data, w, h)
        elif tex['format'] == clbicons.RGBA: rgba = data[:w * h * 4]
        else: return None
        if top is not None and w == h:
            y = int(top * h)
            rgba, h = rgba[y * w * 4:(y + h // 2) * w * 4], h // 2
        w, h, rgba = square(w, h, rgba)
        while w >= 1024:
            rgba, w, h = half(w, h, rgba), w // 2, h // 2
        clbicons.write_png(out, w, h, rgba)
        return key + '.png'


def square(w, h, rgba):
    """the picture of a texture: without its black rows at the top and bottom, and if wider, the square holding most of
    its light, the columns' brightness above the picture's median (an event's backdrop keeps one side dark for its text:
    the Visions of Ruin's star is on the right; The Devouring Winds' clouds are right of the middle)"""
    row = w * 4
    drawn = [y for y in range(h) if max(max(rgba[y * row + c:(y + 1) * row:4]) for c in range(3)) > 4]
    if not drawn: return w, h, rgba
    top, bottom = drawn[0], drawn[-1] + 1
    side = min(w, bottom - top)
    left = (w - side) // 2
    if (top, bottom, side) == (0, h, w): return w, h, rgba
    if side < w:
        step = 4
        lum = [[sum(rgba[y * row + x * 4:y * row + x * 4 + 3]) for y in range(top, top + side, step)] for x in range(0, w, step)]
        median = sorted(l for c in lum for l in c)[len(lum) * len(lum[0]) // 2]
        light = [sum(max(0, l - median) for l in c) for c in lum]
        across, mid = side // step, (w - side) // step // 2
        left = step * max(range(len(light) - across + 1), key=lambda a: (sum(light[a:a + across]), -abs(a - mid)))
    rows = [rgba[y * row + left * 4:y * row + (left + side) * 4] for y in range(top, top + side)]
    return side, side, b''.join(rows)


def half(w, h, rgba):
    """RGBA bytes at half the width and height, each pixel the mean of four"""
    out = bytearray((w // 2) * (h // 2) * 4)
    row = w * 4
    for y in range(h // 2):
        a, b, o = 2 * y * row, (2 * y + 1) * row, y * (w // 2) * 4
        for x in range(w // 2):
            i, j = a + 8 * x, b + 8 * x
            for c in range(4):
                out[o + c] = (rgba[i + c] + rgba[i + 4 + c] + rgba[j + c] + rgba[j + 4 + c] + 2) // 4
            o += 4
    return bytes(out)


def happenings(game, T, icons, pictures, site, warn):
    old = json.load(open(os.path.join(site, 'Data', 'GEN', 'CosmicHappenings.json'), encoding='utf-8-sig'))
    image_of = {e['extraLookup']: e['image'] for e in old if e.get('extraLookup')}
    # the Major ones have no text id there: by name, without its affinity
    image_named = {key_of(re.sub(r'\(.*\)', '', e['name'])): e['image'] for e in old}
    folder = os.path.join(site, 'Icons', 'CosmicHappenings')
    needed_by = units_needing(game, site)
    unlocks = spell_unlocks(game, T, site)
    got = {}
    for rid in game.of_class('TScriptedWorldCrisisResource'):
        group, category = happening_group(game, rid)
        if not group: continue
        if group == 'RealmTrait': category = T.T.get(msgid(fields(game.node(category)).get('field_0')), '')
        f = fields(game.node(rid))
        name = text_of(T, rid, 'Name')
        if name in got: continue    # a copy of one listed
        name_id = msgid(f.get('Name')) or ''
        rows = schedule(game, rid)
        warning = next((int(value(r.get('Turn'))) for r in rows if value(r.get('Name')) == 'Triggering' and value(r.get('Turn'))), None)
        link = refs(f.get('Icon - Default'))
        own = 'category_icon_' + key_of(link[0][0]) if link and group in KIND_ICON_GROUPS else 'icon_' + key_of(name)
        icon = icons.write(link, folder, own)
        if not icon: warn.append('%s: no icon' % name)
        duration = value(f.get('Duration'))
        e = {'key': key_of(name), 'name': name, 'group': group, 'category': category if group != 'Intrigue' else '',
             'dlc': dlc_of(game, rid), 'sub': text_of(T, rid, 'Sub Header'), 'description': text_of(T, rid, 'Description'),
             'duration': int(duration) if duration else None, 'warning': warning,
             'image': image_of.get(re.sub(r'@NAME$', '', name_id)) or image_named.get(key_of(name)), 'icon': icon}
        # an intrigue's effects are in its opening event: its text and choices
        if group == 'Intrigue':
            intro = next((i for r in rows for n, i in refs(r.get('Story Events'))), None)
            if intro:
                S = Story(T, 'this realm', {})
                ef = fields(game.node(intro))
                parts = [S.text(ef[k]) for k in ('Text [Body Header]', 'Text [Body Lore]', 'Text [Body Footer]') if ef.get(k)]
                buttons = fields(ef.get('Buttons')).get('List') if ef.get('Buttons') else None
                worded = lambda t: UNIT_WORD.sub(r'\1\2', t)
                e['story'] = {'text': [worded(p) for p in parts if p],
                              'options': [worded(S.text(fields(b)['Text Button'])) for b in (buttons[1] if buttons and buttons[0] == 'l' else [])]}
        # its events, each with its choices; an intrigue's are its opening event (above) and one random war event over and over
        if group != 'Intrigue':
            e['events'], e['units'] = happening_events(game, T, rid, rows, needed_by, unlocks, warn, follow=group == 'Oceanic')
        # its picture: the one its events show (or its intro's, INTRO_EVENTS, or the opening of the quest whose end starts
        # it, opening_tags, or one the game has unlinked), else upstream's (Toll of Seasons); the intrigues' and the Giant
        # Kings' finishers' have none in the game: their events' scenes (Scene: Intrigue Happening, Scene: Generic
        # ClimeCity Scene) are built in play, a figure before a backdrop of the place, by its culture and climate, or a
        # plain one in an affinity's colour, so they show a stand-in (STAND_IN_PICTURES)
        story_tags = [t for r in rows for n, i in refs(r.get('Story Events')) if i in game.raw for t in tags(fields(game.node(i)).get('Story tags'))]
        if INTRO_EVENTS.get(rid) in game.raw: story_tags += tags(fields(game.node(INTRO_EVENTS[rid])).get('Story tags'))
        story_tags += opening_tags(game, happening_starters(game).get(rid, ()))
        upstream = e['image'] if e['image'] and os.path.exists(os.path.join(folder, e['image'])) else None
        e['image'] = pictures.write(story_tags + tags(f.get('Tags')), folder, 'image_' + e['key'], UNLINKED_PICTURES.get(name) or STAND_IN_PICTURES.get(name),
                                    CHOSEN_PICTURES.get(name)) or upstream
        if not e['image'] and group == 'Oceanic': warn.append('%s: no picture' % name)
        got[name] = e
    for ev, icon in EVENT_HAPPENINGS.items():
        e = event_happening(game, T, icons, folder, ev, icon)
        if e:
            e['image'] = pictures.write(opening_tags(game, [ev]), folder, 'image_' + e['key'], chosen=CHOSEN_PICTURES.get(e['name']))
            got[e['name']] = e
        else: warn.append('%s: no happening of the event' % (game.name(ev) if ev in game.raw else ev))
    for name in STAND_IN_PICTURES:
        if not got.get(name, {}).get('image'): warn.append('%s: no stand-in picture (gone from the game, or its file?)' % name)
    for name, tag in CHOSEN_PICTURES.items():
        if name not in got: warn.append('%s: no happening of that name, for its chosen picture' % name)
        if tag not in pictures.of_any_tag: warn.append('%s: no scene modifier set shows a picture for %s' % (name, tag))
    order = {g: i for i, g in enumerate(('Minor', 'Major', 'Intrigue', 'RealmTrait', 'Special', 'Oceanic'))}
    return sorted(got.values(), key=lambda e: (order[e['group']], e['category'], key_of(e['name'])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: the first .acp in the Mods folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or (aow4diff.mod_acps(cfg) or [None])[0]
    game = Game(cfg, acp)
    game.cfg = cfg
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    T = alltexts.Texts(game, texts)
    WORDS.update(PLAY)
    icons = GameIcons(game, icon_libraries(game))
    warn = []
    head = {'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
            'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None}
    dens, happened = infestations(game, T, texts, site, warn), happenings(game, T, icons, Pictures(game), site, warn)
    # a den's pool a happening places names its tab, as the site lists it (Fiendish Takeover's, Intrigue): the card
    # links to it; not a handcrafted region's (the Colonnade Garden), which the site doesn't list
    tab_of = {e['key']: happening_tab(e) for e in happened}
    for e in dens:
        for p in e['pools']:
            if p.pop('happening', False) and key_of(p['label']) in tab_of: p['happening'] = tab_of[key_of(p['label'])]
    for name, key, rows in (('Infestations', 'infestations', dens),
                            ('Landmarks', 'landmarks', landmarks(game, T, icons, site, warn)),
                            ('Happenings', 'happenings', happened)):
        out = os.path.join(site, 'Data', 'GEN', name + '.json')
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            json.dump({**head, key: rows}, f, indent=1, ensure_ascii=False)
            f.write('\n')
        print('%d %s -> %s' % (len(rows), key, out))
    for w in dict.fromkeys(warn): print('  warning:', w)


if __name__ == '__main__':
    main()
