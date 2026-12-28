"""Where a hero skill outside the skill trees comes from, for an aow4db-style website, read from the live game with a mod on top
if one is given; and which skills of the dump no player can get.

    python heroskills.py --site PATH [--acp MOD.acp | --no-mod]

Writes Data/GEN/HeroSkillSources.json:

    skills    {skill id: [{kind, name}]}: what gives a skill that no skill tree holds and that isn't a signature or an
              affinity skill. kind: Ascension, Secret Spell, Shop, Ruler Background, Ancient Wonder,
              Cosmic Happening, Oceanic Happening, Quest (with hero: a hero quest's), Event, Hero, Infusion, Signature,
              Ruler
    left_out  [{id, name, group, why}]: the dump's skills no player can get, which the old Skill List showed
    texts     {skill resid: text}: a signature skill's own text where the dump gives it none, and the game's text of a
              skill whose dump text has lost a number (signature_texts)
    unlocked_by  {skill resid: [{text} or {skill}]}: what a hero needs before the game offers a signature skill
              (unlock_requirements)
    ambition_rewards  {reward name: text}: an ambition's reward trait whose text is the game's general "Unit has:",
              which the dump gives alone, with what the trait gives listed under it (ambition_rewards)
    classes   [{name, icon}]: the hero classes in the game's order, icon their text icon's tag (hero_trees)
    rulers    [{name, types}]: the kinds of ruler in the game's order, each with its ruler types' names (hero_trees)
    trees     {skill resid: {kind, name, type}}: the skills a class's (kind Class) or a ruler's tree (Ruler) holds, type
              the ruler type when its kind's types have trees of their own (hero_trees)
    affinity  [skill resid]: the skills the empire's affinity offers every hero (affinity_skills)
    kept_to   {skill resid: [ruler]}: the affinity and signature skills only some rulers are offered, by kind or type of
              ruler: the Dragon Lords' and Giant Kings' own Ancient of Earth (kept_to), a Giant King's runes, the Frost
              Giant King's Grand Cascading Rune, the Chaos Dragon's Chaos Transformation (signature_rulers)
    signature {skill resid: affinities}: a signature skill's affinities, "Astral" or "Astral/Chaos" (signature_affinities)
    governors [{name, type, levels}]: the governors a ruler type gives, the others being heroes' (ruler_governors)

The dump's skills (Data/EN/HeroSkills.json) are in a class's or ruler's skill tree (a THeroSkillTreeR holds them), signature
skills (offered by the hero's property), affinity skills (offered by the empire's affinity: nothing holds their id), or
else given by what holds their id: a Pantheon hero bonus (the Ascensions, the Secret Spells), the Training Camp's shop, a
story event (a quest's or adventure's reward), a ruler's background loadout. A skill held by nothing that gives one (only
by skills, an old tree's prerequisites; by an effect; by nothing) or by a story realm's script alone is left out, as are
nameless ones. The ids are found in the resources' raw data, as a script's links aren't decoded (spells.holders).
"""
import argparse, collections, datetime, json, os, re, sys

import aow4diff, alltexts, tooltips
from ancientwonders import text_of, adventure_categories, adventure_category, site_events, story_events
from citytree import Game, fields, msgid, hexid, refs, tags, value
from factions import allows, shared_filters
from spells import holders, unit_has, happening_events, GENERAL_TRAIT_TEXT
from tomes import bonus_trait_kinds

# what holds a skill without giving it: another skill (an old tree's prerequisite), an effect
NOT_GIVERS = {'THeroSkill', 'TFXResource'}
# what holds the skills of a class's or ruler's tree
TREE = 'THeroSkillTreeR'


def plain(s): return re.sub(r'<[^>]+>', '', s or '').strip()


# an exploration site's event: the site's name in the game's files (not always the wonder's: Broken Tower), its story's.
# Only for an event no wonder's adventure sets hold (event_wonders below ties the others as the game does): in this build
# Archon Observatory's Adventure 4 and the Eldritch Realms' umbral Ruins and Tower ("Castle Ruins - Gloom": a set nothing
# holds, which the game picks at play by its tag). Of those only the umbral Ruins' gives anything a hero has, an item
# (Castle Ruins); no game field ties them to a wonder (checked 2026-12-26)
SITE_EVENT = re.compile(r'Exploration Site Event - T\d - \s*(.+?):\s*(.+?)(?:\s*#\d+)?\s+-\s')


def event_title(T, game, rid):
    """a story event's title, its Text [Title] as the game writes it ("Pack Runner")"""
    title = fields(game.node(rid)).get('Text [Title]')
    mid = msgid(fields(title).get('DEFAULT')) if title and title[0] == 'o' else None
    return alltexts.plain_name(T.T.get(mid, '')) if mid else ''


def shop_groups(game):
    """{item group id: {structure}}: the shops, each structure whose shop part (an entry of its Entries) lists the shop item
    groups it sells (Shop Item Groups: the Training Camp's TRAINING_CAMP_SKILLS_ACTIVE...), a shop item being in the
    group its Group ID names. The Beast Wrangler sells BEAST_WRANGLER_HERO_MOUNTS_T2 and _T3; no shop sells _T1, the 14
    mounts of its "Tier 1 Mount" items (Giant Beetle, Grizzly Bear...), with the mod or without, nor does anything else
    name that group (checked 2026-12-26)"""
    out = collections.defaultdict(set)
    def walk(node, rid):
        if node[0] == 'o':
            for label, o, v in node[2]:
                if label == 'Shop Item Groups' and v[0] == 'l':
                    for g in v[1]: out[value(g)].add(rid)
                else: walk(v, rid)
        elif node[0] == 'l':
            for x in node[1]: walk(x, rid)
    for rid in game.of_class('TStructureR'): walk(game.node(rid), rid)
    return dict(out)


class Named:
    def __init__(self, game, T, site):
        self.game, self.T = game, T
        read = lambda *p: json.load(open(os.path.join(site, *p), encoding='utf-8-sig'))
        wonders = read('Data', 'GEN', 'AncientWonders.json')['wonders']
        self.wonders = {w['name'].lower(): w['name'] for w in wonders}
        # a site's name in the files -> the wonders telling its stories, by their titles (Forlorn Puppeteer: Fractured
        # Tower's and Lost Wizard Tower's; "Raiders #01" is Raiders of the Hero Item)
        stories = [(s['title'].lower(), w['name']) for w in wonders for s in w.get('stories', []) if s.get('title')]
        self.site_wonders = collections.defaultdict(set)
        for rid in game.of_class('TStoryEventResource'):
            m = SITE_EVENT.match(game.name(rid))
            if m:
                story = m.group(2).strip().lower()
                self.site_wonders[m.group(1).strip().lower()] |= {w for t, w in stories if t == story or t.startswith(story + ' ')}
        # a story event -> the wonders telling it, as the game ties them: a wonder's adventure category's sets, each
        # set's events (Cinren's Arcanum Adventure is one of the Shrouded Arcanum's, which no file name says); a site's
        # event that no wonder's sets hold (Archon Observatory, Castle Ruins, Tower) goes by its name above
        cats, events = adventure_categories(game), site_events(game)
        self.event_wonders = collections.defaultdict(set)
        for rid in game.of_class('TSectorBaseR'):
            name = self.wonders.get(alltexts.plain_name(text_of(T, rid, 'Screen Name')).lower())
            cat = cats.get(adventure_category(game, rid))
            if not name or not cat: continue
            for n, s in refs(fields(game.node(cat)).get('Sets')):
                if s in game.raw:
                    for e in story_events(game, s, events): self.event_wonders[e].add(name)
        # what the rest of a source is, from the game's links (2026-12-26, the maintainer: "Yes, do all three"; were the
        # resources' names: "Secret Spell", "Ascended ", "Minor Happening (Cosmic|Oceanic) - <name> - ", "Hero Quest",
        # "Primal Subculture Quest", "Ysariel", "Shop_", the dwellings' and the Culture_ packs' words in heroitems.py):
        # a happening's events (spells.happening_events, as the Spells pages' sources);
        self.happening_of, self.happening_of_pack = happening_events(game, T, site)
        # an Ascension or a Secret Spell, by what its filter names (tomes.bonus_trait_kinds);
        self.bonus_kind = bonus_trait_kinds(game)
        # a quest's events: those a quest links, a quest being a resource with an Intro event (TQuestResource, a hero's
        # THeroQuestResource, a Free City's THouseQuestResource, TCityQuestResource...), named by its Intro event's
        # title, the only name the game gives it (its own Name is empty; prophecies.py names a Vision so), or no name
        # where the title is filled in in play ("Into the <<G:den,EventStackLeader>>", "Retrieving the {EventArtifact}")
        self.quest_of = {}
        classes = {}
        for r in game.raw: classes.setdefault(game.cls(r), r)
        quests = sorted(c for c, r in classes.items() if game.node(r) and game.node(r)[0] == 'o' and 'Intro event' in fields(game.node(r)))
        for cls in sorted(quests, key=lambda c: c != 'THeroQuestResource'):
            for q in game.of_class(cls):
                f = fields(game.node(q))
                title = next((t for n, e in refs(f.get('Intro event')) for t in [event_title(self.T, game, e)] if t), '')
                if re.search(r'[{<]', title): title = ''
                for n, e in alltexts.all_refs(game.node(q)):
                    if e in game.raw and game.cls(e) == 'TStoryEventResource':
                        self.quest_of.setdefault(e, {'kind': 'Quest', 'name': title, 'hero': cls == 'THeroQuestResource'})
        # a shop: a structure whose shop part lists the item groups it sells (Shop Item Groups), a shop item's Group ID
        self.shop_groups = shop_groups(game)
        self.shops = {s for ss in self.shop_groups.values() for s in ss}
        self.held = {}

    def holders(self, ids):
        new = sorted({i for i in ids if i not in self.held})
        if new:
            found = holders(self.game, new)
            for i in new: self.held[i] = found.get(i, set())
        return {i: self.held[i] for i in ids}

    def shop(self, item):
        """a shop item's shop as a source, None for an item in a group no shop sells"""
        shops = sorted(self.shop_groups.get(value(fields(self.game.node(item)).get('Group ID')), ()))
        return {'kind': 'Shop', 'name': self.text(shops[0])} if shops else None

    def wonder(self, site):
        """the wonder an exploration site's events are of: by its name, else by its stories' titles"""
        key = site.strip().lower()
        return self.wonders.get(key) or ' or '.join(sorted(self.site_wonders.get(key, ()))) or site.strip()

    def text(self, rid):
        for field in ('Screen Name', 'Name', 'Hero Skill Name', 'NameLink', 'Title'):
            node = fields(self.game.node(rid)).get(field)
            if node and node[0] == 'o' and msgid(node):
                t = alltexts.plain_name(text_of(self.T, rid, field))
                if t: return t
        return None

    def story_realm(self, rid):
        """a story realm's event, which no normal map has: in a story realm's pack (a DLC's StoryRealm, the base game's
        Base_ShadowRealm and the like; not Happenings_Cosmic_Events_EldritchRealms), or named for one"""
        return bool(re.search(r'StoryRealm|Realm_Scripts|/Base_\w+Realm\.rpk', self.game.pack[rid]) or
                    re.match(r'\s*(EnA|Ena|AP\d|ER\d|DD\d|GK\d|EA\d|SotAM?\d|ToB\d)', self.game.name(rid)))

    def source(self, rid):
        """what a resource holding a skill is, as a source; None for what gives none (a story realm's script)"""
        game = self.game
        cls, name = game.cls(rid), game.name(rid)
        if cls == 'TPlayerEmpireHeroBonusTrait':
            # its Name as the game shows it: "Ascension: Paladin", "Secret Spell: Fanfare of Mercy"
            kind = self.bonus_kind.get(rid)
            return {'kind': kind, 'name': self.text(rid) or name} if kind else None
        if cls == 'THeroSkillShopItem': return self.shop(rid)
        if cls == 'TLoadoutLordPerk':
            # a loadout a ruler type or its background unlocks offer (the Staff of Necromancy's template), as heroitems.py
            # counts a starting loadout; not one a premade ruler alone has (Ysariel's)
            by = {game.cls(x) for x in self.holders([rid])[rid]}
            if not by & {'TLordTypeTemplate', 'THeroMainType', 'TPropertyUnlockSettings', 'TPlayerEmpireItem'}: return None
            return {'kind': 'Ruler Background', 'name': self.text(rid) or name}
        if cls == 'TStoryEventResource':
            if self.story_realm(rid): return None
            if self.event_wonders.get(rid): return {'kind': 'Ancient Wonder', 'name': ' or '.join(sorted(self.event_wonders[rid]))}
            m = re.match(r'Exploration Site Event - T\d - \s*(.+?):', name)
            if m: return {'kind': 'Ancient Wonder', 'name': self.wonder(m.group(1))}
            h = self.happening_of.get(rid) or self.happening_of_pack.get(game.pack[rid])
            if h: return {'kind': ('Oceanic' if h['group'] == 'Oceanic' else 'Cosmic') + ' Happening', 'name': plain(h['name'])}
            if rid in self.quest_of: return dict(self.quest_of[rid])
            return {'kind': 'Event', 'name': 'Event'}
        if cls == 'THeroUnitR': return {'kind': 'Hero', 'name': self.text(rid) or name}
        if cls == 'TEquipmentUpgradeR': return {'kind': 'Infusion', 'name': self.text(rid) or name}
        if cls == 'TSignatureHeroSkill': return {'kind': 'Signature', 'name': self.text(rid) or name}
        if cls in ('TShopItem', 'TLordDefinition'): return {'kind': 'Ruler', 'name': self.text(rid) or name}
        return None


def build(game, T, site):
    skills = json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig'))
    held = holders(game, [hexid(s['resid']) for s in skills])
    named = Named(game, T, site)
    affinity = set(affinity_skills(game))
    sources, left_out = {}, []
    for s in skills:
        rid = hexid(s['resid'])
        by = held.get(rid, set())
        out = lambda why: left_out.append({'id': s['id'], 'name': s['name'], 'group': s.get('group_name'), 'why': why})
        if not s['name'].strip():
            out('No name')
            continue
        if s['type'] == 'signature' or str(s['resid']) in affinity: continue
        if any(game.cls(u) == TREE for u in by): continue
        found = {}
        for u in by:
            if game.cls(u) in NOT_GIVERS: continue
            src = named.source(u)
            if src: found.setdefault((src['kind'], src['name']), src)
        if found:
            sources[s['id']] = sorted(found.values(), key=lambda x: (x['kind'], x['name']))
        elif any(game.cls(u) == 'THeroSkill' for u in by):
            out('Only other skills hold it: an old tree\'s prerequisite')
        elif by:
            out('Only a story realm or an effect holds it')
        else:
            out('Nothing gives it' + (' (the game\'s Invalid Hero Skills group)' if s.get('group_name') == 'Invalid Hero Skills' else ''))
    return sources, left_out


# a number the dump's text has lost: a % with no number before it ("revived with % of its total Hit Points"), a + or - with
# none after it ("+ Retaliation Attack"), a radius of no size ("a -hex radius")
LOST_VALUE = re.compile(r'(?<![\d}])%|(?<![\w}])[+-](?=\s|<)|(?<!\d)-hex\b')


def signature_texts(game, T, site, left_out):
    """{resid: text} of the signature skills the dump gives no text, only their ability, that have one of their own: the
    text the game shows when one is offered, before what it unlocks. The ability tells less: Elder of Shadow's says only
    "Whenever a unit is slain, this unit heals for 10 Temporary Hit Points", its own text the +20 Hit Points, +1 Defense and
    +1 Resistance too; a Giant King's rune's says nothing of its Mana upkeep. Each skill's text is filled in with its own
    values, as the runes share theirs: Reflecting Rune adds 10 Mana in the first slot, 20 in the third. Keyed by resid, as
    the dump's ids are not all unique. As the game shows it, slips included: Paragon of Materium's links the Materium
    Dedication's text (+1 Defense, which Initiate, Adept and Master give), not its own (+1 Retaliation Attack).
    And the text of a skill the site shows whose dump text has lost a number (LOST_VALUE), filled in by the game as it
    shows it: Raise Undead's "revived with 60% of its total Hit Points", the Staff of Necromancy's ruler background
    skill (2026-12-26, the maintainer: "fix Raise Undead"), where the dump has "with %"; not when the game's own text
    lacks it too"""
    skills = json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig'))
    out_ids = {s['id'] for s in left_out}
    out = {}
    for s in skills:
        lost = s['id'] not in out_ids and LOST_VALUE.search(plain(s.get('description')))
        if not lost and (s['type'] != 'signature' or s.get('description')): continue
        rid = hexid(s['resid'])
        if rid not in game.raw: continue
        # a signature skill's value only from its own resources, as the game fills it: Paragon of Materium's "+ Defense";
        # a lost number from wherever the game finds it (Raise Undead's 60% is its ability's, which the skill gives)
        T.reach_only = not lost
        try: text = text_of(T, rid, 'Screen Description')
        finally: T.reach_only = False
        if plain(text) and not (lost and LOST_VALUE.search(plain(text))): out[str(s['resid'])] = text
    return out


def plain_link(s):
    """a text's words, without its icons and link markup: "Astral" of "<arcana></arcana> [hyperlink,...]Astral[/hyperlink]\""""
    return re.sub(r'\[/?hyperlink[^\]]*\]', '', plain(s)).strip()


def hero_trees(game, T):
    """(classes, rulers, trees): the hero classes, each its skill tree's, in the game's order; the kinds of ruler, each
    with its ruler types, in the game's order; and {skill resid: {kind, name, type}} of the skills a class's or ruler's
    tree holds (2026-12-26, the maintainer: "replace them all with game data"; the site had them typed in).
    A class is a THeroArchetype with a Hero Skill Tree that stands for no other (no Real Archetype Link: the old dragon
    and Eldritch archetypes do), by its Display Order (Warrior, Defender, Ranger; Elementalist, Ritualist, Warlock;
    Battlesaint, Death Knight, Spellblade), named and iconed as its Screen Name ("<classWarrior></classWarrior> Warrior").
    A kind of ruler is a THeroMainTypeCategory (Champion, Wizard King, Dragon Lord, Eldritch Sovereign, Giant King,
    Elder Vampire, by its DisplayOrder), its types the THeroMainTypes of its Category Name that the Faction Creator shows
    (not the Usurper Lord's); a type's Hero Skill Trees (a ruler's and a hero's) are its kind's. A skill of one type's
    trees, when its kind's types have trees of their own (the Giant Kings' clans), has that type: Fire Giant King"""
    def order(rid, field):
        return int(value(fields(game.node(rid)).get(field)) or 0)
    classes, class_of_tree = [], {}
    for rid in sorted(game.of_class('THeroArchetype'), key=lambda r: order(r, 'Display Order')):
        f = fields(game.node(rid))
        tree = refs(f.get('Hero Skill Tree'))
        if not tree or refs(f.get('Real Archetype Link')): continue
        text = alltexts.plain_name(text_of(T, rid, 'Screen Name'))
        m = re.match(r'\s*<(\w+)></\1>\s*(.+)', text)
        classes.append({'name': (m.group(2) if m else plain(text)).strip(), 'icon': m.group(1) if m else None})
        class_of_tree[tree[0][1]] = classes[-1]['name']
    kinds = {}
    for rid in game.of_class('THeroMainTypeCategory'):
        f = fields(game.node(rid))
        kinds[value(f.get('Category Name'))] = (order(rid, 'DisplayOrder'), alltexts.plain_name(text_of(T, rid, 'ScreenNameLink')))
    types, trees_of_type, kind_of_type = collections.defaultdict(list), {}, {}
    for rid in sorted(game.of_class('THeroMainType'), key=lambda r: (order(r, 'Display order'), r)):
        f = fields(game.node(rid))
        kind = value(f.get('Category Name'))
        if value(f.get('Display in Faction Creation')) == 'false' or kind not in kinds: continue
        types[kind].append(rid)
        kind_of_type[rid] = kind
        trees_of_type[rid] = frozenset(t for k in ('Hero Skill Tree', 'Hero Skill Tree (Non Ruler)') for n, t in refs(f.get(k)))
    name = lambda rid: alltexts.plain_name(text_of(T, rid, 'Screen Name'))
    rulers = [{'name': kinds[k][1], 'types': [name(t) for t in ts]} for k, ts in sorted(types.items(), key=lambda kv: kinds[kv[0]])]
    owners = collections.defaultdict(list)
    for tree in game.of_class('THeroSkillTreeR'):
        nodes = fields(game.node(tree)).get('Nodes')
        skills = {i for node in (nodes[1] if nodes and nodes[0] == 'l' else []) for n, i in refs(fields(node).get('GetSkillLink'))}
        if tree in class_of_tree: by = [('Class', class_of_tree[tree], None)]
        else: by = [('Ruler', kinds[kind_of_type[t]][1], t) for t in trees_of_type if tree in trees_of_type[t]]
        for s in skills: owners[s] += by
    trees = {}
    # in id order (a tree's skills are a set, whose order changes from one run to the next)
    for s, by in sorted(owners.items(), key=lambda kv: int(kv[0], 16)):
        held = sorted({(k, n) for k, n, t in by})
        if len(held) > 1: print('  %s: in the trees of %s; the site shows the first' % (game.name(s), held))
        kind, owner = held[0]
        entry = {'kind': kind, 'name': owner}
        its = {t for k, n, t in by if t and (k, n) == held[0]}
        if len(its) == 1:
            t = next(iter(its))
            if len({trees_of_type[o] for o in types[kind_of_type[t]]}) > 1: entry['type'] = name(t)
        trees[str(int(s, 16))] = entry
    return classes, rulers, trees


def affinity_skills(game):
    """the resids of the skills every hero is offered by the empire's affinity: those of the Default Skill Groups of the
    game's hero settings (THeroGlobalSettings: the Affinity Hero Skill Group), by their Group Link"""
    groups = {g for r in game.of_class('THeroGlobalSettings') for n, g in refs(fields(game.node(r)).get('Default Skill Groups'))}
    return sorted(str(int(s, 16)) for s in game.of_class('THeroSkill') if {g for n, g in refs(fields(game.node(s)).get('Group Link'))} & groups)


def kept_to(game, T, affinity):
    """{skill resid: ["Dragon Lord", "Giant King"]}: of the skills the empire's affinity offers, those only some kinds of
    ruler can have, by their Hero Requisite Filter: a TUnitRequisite it must have, or one of those it asks for, which the
    unit of the ruler type's template (its Lord Type Template's Unit Link) has. Skills of the same name and text are told
    as one (the Dragon Lords' and the Giant Kings' Ancient of Earth)"""
    order, units = {}, collections.defaultdict(set)
    for rid in game.of_class('THeroMainTypeCategory'):
        f = fields(game.node(rid))
        order[value(f.get('Category Name'))] = (int(value(f.get('DisplayOrder')) or 0), alltexts.plain_name(text_of(T, rid, 'ScreenNameLink')))
    for rid in game.of_class('THeroMainType'):
        f = fields(game.node(rid))
        if value(f.get('Display in Faction Creation')) == 'false' or value(f.get('Category Name')) not in order: continue
        for n, t in refs(f.get('Lord Type Template')):
            for m, u in refs(fields(game.node(t)).get('Unit Link')):
                units[order[value(f.get('Category Name'))]] |= {i for k, i in refs(fields(game.node(u)).get('Requisites'))} if u in game.raw else set()
    rulers = collections.defaultdict(set)
    skills = {}
    for resid in affinity:
        f = fields(game.node(hexid(resid)))
        wanted = {i for k in ('Required Requisites', 'Must Have Requisites') for n, i in refs(fields(f.get('Hero Requisite Filter')).get(k))}
        if not wanted: continue
        skills[resid] = (msgid(f.get('Screen Name')), msgid(f.get('Screen Description')))
        rulers[skills[resid]] |= {kind for kind, has in units.items() if wanted & has}
    return {resid: [name for n, name in sorted(rulers[key])] for resid, key in skills.items() if rulers[key]}


def signature_rulers(game, T, site):
    """({skill resid: ["Frost Giant King"]}, [skill resid]): the signature skills only some rulers are offered, and those no
    ruler is. A ruler type's Lord Type Template has a signature skill path: at levels 4, 8, 12 and 16 a tag filter each,
    which lets through the skills with the right tags (a skill's Tag Set: a tag set by name, or tags of its own). So a
    Giant King is offered the runes, and of the Grand Cascading Rune's four copies the one of their element, tagged
    GrandRune.GrandFrostRune; an Eldritch Sovereign and an Elder Vampire their own (2026-12-29, the maintainer: "I believe
    the 4 Cascading Runes are tied to the Giant King types."). A Dragon Lord's background has a template with a path of
    its own: a Chaos Dragon is offered the Chaos Transformation and their own copy of each breath, whose Frostbreath alone
    turns Burning into Ghostfire. Copies the site shows as one (same name, text, affinity and abilities) are told as one.
    Named by the kind of ruler if all of it are offered the skill ("Giant King"), "Dragon Lord except Shadow Dragon" if all
    but one of several are, else each. One of the path heroes share with the Champions and Wizard Kings is everyone's: not
    listed"""
    shared = shared_filters(game)

    def held(skill):
        f = fields(fields(game.node(skill)).get('Tag Set'))
        return set(tags(f.get('field_1')) or []) | {t for n, r in refs(f.get('TagSetLink')) if r in game.raw for t in tags(fields(game.node(r)).get('Name')) or []}

    def path_of(node):
        for n, t in refs(node):
            for m, path in refs(fields(fields(game.node(t)).get('Signature Hero Skill Path')).get('SignatureHeroSkillPathResourceLink')): return path

    def offers(path):
        entries = fields(fields(fields(game.node(path)).get('Path')).get('Path Settings')).get('Entries')
        filters = [fields(e).get('Tag Filter') for e in (entries[1] if entries and entries[0] == 'l' else [])]
        return {s for s, has in skills.items() if any(allows(shared, x, has) for x in filters)}
    order = lambda rid, field: int(value(fields(game.node(rid)).get(field)) or 0)
    name = lambda rid: plain(alltexts.plain_name(text_of(T, rid, 'Screen Name')))
    skills = {s: held(s) for s in game.of_class('TSignatureHeroSkill')}
    kinds = {value(fields(game.node(r)).get('Category Name')): r for r in game.of_class('THeroMainTypeCategory')}
    backgrounds = collections.defaultdict(list)
    for rid in sorted(game.of_class('THeroTraitProperty'), key=lambda r: (order(r, 'Display Order'), r)):
        f = fields(game.node(rid))
        if value(f.get('Category')) != 'Background': continue
        for n, t in refs(f.get('Main Type Link')): backgrounds[t].append((name(rid).split(': ')[-1].strip(), path_of(f.get('Lord Type Template'))))
    # {kind: {ruler: path}}: a kind's types, or the backgrounds of one whose paths are not its own
    rulers = collections.defaultdict(dict)
    for rid in sorted(game.of_class('THeroMainType'), key=lambda r: (order(r, 'Display order'), r)):
        f = fields(game.node(rid))
        kind = value(f.get('Category Name'))
        if value(f.get('Display in Faction Creation')) == 'false' or kind not in kinds: continue
        path = path_of(f.get('Lord Type Template'))
        rulers[kind].update({n: p for n, p in backgrounds[rid] if p and p != path} or {name(rid): path})
    offered = {path: offers(path) for its in rulers.values() for path in its.values() if path}
    everyone = {s for kind in ('ASCENDED_MORTAL', 'WIZARD_KING') for path in rulers[kind].values() for s in offered[path]}
    cards = collections.defaultdict(list)
    affinities = signature_affinities(game, T)
    for s in json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig')):
        if s['type'] != 'signature' or hexid(s['resid']) not in skills: continue
        cards[s['name'], s.get('description'), affinities.get(str(s['resid'])), tuple(a['slug'] for a in s.get('abilities') or [])].append(hexid(s['resid']))
    out, none = {}, []
    for copies in cards.values():
        names = []
        for kind in sorted(rulers, key=lambda k: order(kinds[k], 'DisplayOrder')):
            its = rulers[kind]
            by = [r for r, path in its.items() if path and offered[path] & set(copies)]
            others = [r for r in its if r not in by]
            whole = alltexts.plain_name(text_of(T, kinds[kind], 'ScreenNameLink'))
            if not others: names.append(whole)
            elif len(others) == 1 and len(by) > 2: names.append('%s except %s' % (whole, others[0]))
            else: names += by
        for s in copies:
            if s in everyone: continue
            if names: out[str(int(s, 16))] = names
            else: none.append(str(int(s, 16)))
    return dict(sorted(out.items(), key=lambda kv: int(kv[0]))), none


def signature_affinities(game, T):
    """{skill resid: "Astral"}: the affinities of a signature skill's Hero Property (its Hero Property Link, a
    THeroAttributeProperty: Astral Property; Astral/Chaos Property, two), each by its own short link's words, joined by
    "/" ("Astral/Chaos"); was the property's name in the dump less " Property\""""
    out = {}
    for s in game.of_class('TSignatureHeroSkill'):
        prop = refs(fields(game.node(s)).get('Hero Property Link'))
        if not prop or prop[0][1] not in game.raw: continue
        affinities = fields(game.node(prop[0][1])).get('Affinities')
        names = [plain_link(text_of(T, a, 'Hyperlink - Short')) for v in (affinities[1] if affinities and affinities[0] == 'l' else [])
                 for n, a in refs(fields(v).get('Attribute')) if a in game.raw]
        if names: out[str(int(s, 16))] = '/'.join(names)
    return out


def letters(s):
    """a text's letters alone, to tell texts apart that the dump and the game write with other markup and numbers"""
    return re.sub(r'[^a-z]', '', re.sub(r'\[[^\]]*\]|<[^>]*>', '', (s or '').lower()))


def node_text(T, rid, link):
    """the text of a text link inside a resource's field (a governor's level), filled in as text_of fills a field's, its
    plurals as the game writes them ("<<m:City Structure>>": City Structures)"""
    mid = msgid(link) if link else None
    if not mid or mid not in T.T: return ''
    found = tooltips.links(link)
    vals = {k: v for k, v in found[0][2] if v not in (None, '')} if found else {}
    return alltexts.many(re.sub(r'<<c:(.*?)>>', r'\1', T.fill(T.T[mid], vals, mid, (rid,)) or ''))


def ruler_governors(game, T):
    """[{name, type, levels}]: the governors a ruler is, those a ruler type's template gives (a TLordTypeTemplate's Hero
    Traits: Champion, Wizard King, Dragon Lord, Eldritch Sovereign, the Giant Kings' and the Elder Vampire's; the
    others a hero has); was a list of their ids on the site. A governor is a THeroTraitProperty of Category Governance.
    type: the ruler type whose template gives it, when another of its kind's types has a governor of the same name (a
    Giant King's for each clan). levels: its levels' texts' letters, '|'-joined, which tell the dump's copies apart (the
    dump has the four Giant King Governors, named alike, with no id of their own)"""
    from spells import holders
    govs = [r for r in game.of_class('THeroTraitProperty') if value(fields(game.node(r)).get('Category')) == 'Governance']
    held = holders(game, govs)
    type_of_template = {}
    for rid in game.of_class('THeroMainType'):
        for n, t in refs(fields(game.node(rid)).get('Lord Type Template')): type_of_template[t] = rid
    out = []
    for g in govs:
        templates = [u for u in held.get(g, ()) if game.cls(u) == 'TLordTypeTemplate']
        if not templates: continue
        entries = fields(fields(game.node(g)).get('Governor Level Settings') or ('o', '', [])).get('Entries')
        levels = [letters(node_text(T, g, fields(e).get('Effect Description'))) for e in (entries[1] if entries else [])]
        types = {type_of_template[t] for t in templates if t in type_of_template}
        out.append({'name': alltexts.plain_name(text_of(T, g, 'Screen Name')), 'type': alltexts.plain_name(text_of(T, types.pop(), 'Screen Name')) if len(types) == 1 else None,
                    'levels': '|'.join(l for l in levels if l)})
    names = collections.Counter(g['name'] for g in out)
    for g in out:
        if names[g['name']] == 1: g['type'] = None
    return sorted(out, key=lambda g: (g['name'], g['type'] or ''))


def unlock_entries(node):
    """the TUnlockSettings in an Unlock Requirements"""
    if not node: return []
    if node[0] == 'o':
        own = [fields(node)] if node[1] == 'TUnlockSettings' else []
        return own + [e for l, o, v in node[2] for e in unlock_entries(v)]
    if node[0] == 'l': return [e for x in node[1] for e in unlock_entries(x)]
    return []


def unlock_requirements(game, T, site):
    """{resid: [requirement]}: what the game asks of a hero before it offers a signature skill, as its tooltip ends
    "Unlocked by:" with it. An affinity at a level, {text}: the number and the affinity's own link ("8 [Materium icon]
    Materium Affinity": Initiate, Adept, Master and Paragon of an affinity ask 1, 3, 6 and 8 of it). Or another signature
    skill, {skill: resid}: Cosmic Caster and Havoc Caster ask for Madcaster, Elite March for Gravemarch. From each skill's
    Unlock Requirements"""
    skills = json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig'))
    out = {}
    for s in skills:
        if s['type'] != 'signature': continue
        rid = hexid(s['resid'])
        if rid not in game.raw: continue
        reqs = []
        for e in unlock_entries(fields(game.node(rid)).get('Unlock Requirements')):
            kind = value(e.get('Entry Type'))
            if kind == 'Affinity':
                affinity = refs(e.get('Affinity Definition'))
                if affinity and affinity[0][1] in game.raw:
                    reqs.append({'text': '%s %s' % (value(e.get('Required Value')), text_of(T, affinity[0][1], 'Hyperlink'))})
            elif kind == 'Base Hero Skill':
                skill = refs(e.get('Base Hero Skill'))
                if skill: reqs.append({'skill': int(skill[0][1], 16)})
            else:
                print('  %s: an unlock requirement the site does not show (%s)' % (s['name'], kind))
        if reqs: out[str(s['resid'])] = reqs
    return out


def ambition_rewards(game, T, site):
    """{name: text} of the ambitions' reward traits (THeroTraitProperty) whose text is the game's general "Unit has:"
    (HERO_TRAIT@COMBAT_GENERAL@DESCRIPTION), which the dump gives alone: the text with a bullet for each of the trait's
    Unit Properties, linked by its DataStoreTag as the game's texts link it (Demolitionist: Summon Devastator Sphere;
    Intimidating: Intimidating Aura, Vicious Killer). By name, as the dump's ambitions (Data/EN/Destinies.json) name their
    rewards; only theirs, as the site shows no other hero trait"""
    names = {r['name'] for a in json.load(open(os.path.join(site, 'Data', 'EN', 'Destinies.json'), encoding='utf-8-sig'))
             for g in a['ambitions'] for r in g['reward_properties']}
    out = {}
    for rid in game.of_class('THeroTraitProperty'):
        if msgid(fields(game.node(rid)).get('Screen Description')) != GENERAL_TRAIT_TEXT: continue
        name = plain(text_of(T, rid, 'Screen Name'))
        if name not in names: continue
        missing = []
        more = unit_has(game, T, rid, missing)
        for n in missing: print('  ambition reward %s: a property with no tag to link (%s)' % (name, n))
        if more: out[name] = text_of(T, rid, 'Screen Description') + more
    return out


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
    game = Game(cfg, acp)
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    T = alltexts.Texts(game, texts)
    sources, left_out = build(game, T, site)
    own_texts = signature_texts(game, T, site, left_out)
    unlocked_by = unlock_requirements(game, T, site)
    rewards = ambition_rewards(game, T, site)
    classes, rulers, trees = hero_trees(game, T)
    governors = ruler_governors(game, T)
    affinity = affinity_skills(game)
    kept = kept_to(game, T, affinity)
    signature_kept, none = signature_rulers(game, T, site)
    kept.update(signature_kept)
    lost = {s['id'] for s in left_out}
    skills = json.load(open(os.path.join(site, 'Data', 'EN', 'HeroSkills.json'), encoding='utf-8-sig'))
    for s in skills:
        if str(s['resid']) in none and s['id'] not in lost: print('  %s (%s): a signature skill no ruler is offered' % (s['name'], s['resid']))
    out = os.path.join(site, 'Data', 'GEN', 'HeroSkillSources.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, 'skills': sources, 'left_out': left_out,
                   'texts': own_texts, 'unlocked_by': unlocked_by, 'ambition_rewards': rewards, 'classes': classes,
                   'rulers': rulers, 'trees': trees, 'affinity': affinity, 'kept_to': kept, 'signature': signature_affinities(game, T),
                   'governors': governors},
                  f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d skills outside the trees given by something, %d left out, %d own texts, %d with an unlock requirement, %d'
          ' ambition rewards\' texts, %d classes, %d kinds of ruler, %d tree skills, %d ruler governors -> %s' % (
              len(sources), len(left_out), len(own_texts), len(unlocked_by), len(rewards), len(classes), len(rulers), len(trees),
              len(governors), out))


if __name__ == '__main__':
    main()
