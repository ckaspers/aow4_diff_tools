"""What a faction is made of, for the Faction Traits page and the Faction Creator of an aow4db-style website, read from the
live game with a mod on top if one is given: the ruler types with their clans, bloodlines and dragons, the cultures with
their sub-cultures, the forms, the hero classes and the readings of the Archon Prophecy's Visions; and what of these and of
the form and society traits can't go together.

    python factions.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/FactionCreation.json (typed by hand upstream), a list in the game's order of

    type         "Ruler Origin", "SubType" (of a ruler type), "Culture", "SubCulture", "Skin" (a form), "Class",
                 "SubSociety" (a Vision's reading)
    id           the site's name for it: links to the page, share links (BuilderLookup.json) and its picture go by it. One the
                 file has keeps it, found by its resid (a reading by the id); a new one is named after its Screen Name
    resid        the game's resource
    name         its Screen Name
    icon         its picture, Icons/FactionCreation/<icon>.png
    affinity     "<empireorder></empireorder>,<empireorder></empireorder>": one for each point it gives
    DLC          the DLC it comes with, by the pack it is in
    requirement  of a sub-type, sub-culture or reading: the name of what it is of
    bio, lore, description  its texts, filled in, in the site's format
    incompatible [{name}]: the society and form traits a culture or sub-culture can't go with, the classes a ruler type can't
                 have, the ruler types that can't have a class

and Data/GEN/TraitExtras.json:

    form_groups  the groups of form traits in the game's order: [{name, one}], one: a form can have only one of them
    incompatible {a trait's id in the dump (Data/EN/Traits.json): [{name}]}: the traits, cultures and sub-cultures it can't go
                 with

Where the game has them:
- a ruler type is a THeroMainTypeCategory (Champion, Wizard King...), its sub-types the THeroMainTypes of its Category Name
  that the faction creation shows (Display in Faction Creation), when it has more than one: the Giant King's and the Elder
  Vampire's. The Dragon Lord's are its loadouts instead (its Equipment Selection Header is "Select your type:"): the
  TLoadoutLordPerks its Lord Type Template's Unlock Property unlocks, three claws for each kind of dragon ("Astral Dragon -
  Warclaw"), told as one: "Dragon Claw, Armored Claw or Warclaw";
- a culture, a sub-culture and a form are each a TFactionPropertyGiver, by its Type; its affinity is its Hero Affinities;
- a class is a THeroArchetype as heroskills.py reads them, its text that of its concept ("Hero Class: Warrior"); the ruler
  types that can't have it are those whose Lord Type Template's Archetype TagFilter leaves its tags out (a Dragon Lord is no
  Ranger);
- a reading is prophecies.py's, its affinity what its first lines give ("gains +2 <empireorder></empireorder>").

What can't go together: a trait's (TRaceTrait) Incompatible Race Traits, and its Incompatible TagFilter, "a tagfilter for things
that are incompatible with this trait. Currently used on forms, cultures and other traits", by the editor's words: a filter
holds for what may go with it, so it lists what must be missing ("NOT Contains Modularity.Culture.Oathsworn.Righteousness").
Its Incompatible Categories are groups of form traits none of which may go with it: its own (Mounts, Flaws, and Adaptations,
whose Hunters name each other), so that a form can have only one of those. Either of the two may name the other, so each is
listed on both.
"""
import argparse, datetime, json, os, re, sys

import aow4diff, alltexts, prophecies, tooltips
from citytree import Game, fields, msgid, refs, tags, value
from unitextras import subculture_givers
from worldmap import dlc_of

AFFINITIES = {'Astral': 'empirearcana', 'Nature': 'empirenature', 'Shadow': 'empireshadow', 'Order': 'empireorder',
              'Chaos': 'empirechaos', 'Materium': 'empirematter'}
READING = re.compile(r'\+(\d+) <\w+></\w+> \[hyperlink,GLOBAL\.(\w+)Concept\]\2 Affinity')    # "gains +2 [order/] Order Affinity"
VISIONS = {'destiny': 'Vision of Destiny', 'promise': 'Vision of Promise', 'ruin': 'Vision of Ruin'}
# a tag filter's groups, by the editor's words: "All / One or More / Exactly one of the following must be true"; 'mode 20' has
# nothing in it
GROUPS = {'Always': all, 'All': all, 'One or More': any, 'Exactly one (and no others)': lambda checks: checks.count(True) == 1, 'mode 20': all}
# its Selection Header: a ruler type whose loadouts are its types (the Dragon Lord's)
SELECT_TYPE = 'INTERFACE@TEXT@SELECT_TYPE'


def bare(s): return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>|\[/?hyperlink[^\]]*\]', '', s or '')).strip()


def allows(shared, node, held):
    """whether a tag filter lets a thing with these tags through; None where it has no conditions. shared: the filters it can
    name ("uses 'Giant Kings - Grand Rune - Frost - TagFilter'"), by name (shared_filters)"""
    if not node or node[0] != 'f' or not node[1]: return None
    uses = re.match(r"uses '(.*)'$", node[1][0])
    if uses: return allows(shared, shared[uses[1]], held)
    return passes(node[1], held)


def passes(lines, held):
    """a group's line and its conditions; a group among them holds all that follow it (the only one, and the last, in
    every filter read here: the Eldritch Sovereign's classes, not DEFUNCT and one or more of the four casters). A tag is
    held as it is ("Contains"), not by one under it: that is the editor's "Contains inherited" (a Fire Giant King is offered
    GrandRune and GrandRune.GrandFireRune, not GrandRune.GrandFrostRune)"""
    checks = []
    for i, line in enumerate(lines[1:], 1):
        m = re.match(r"(NOT )?Contains( inherited)? '([^']*)'", line)
        if m: checks.append(any(t == m[3] or m[2] and t.startswith(m[3] + '.') for t in held) != bool(m[1]))
        elif line.removeprefix('NOT ') in GROUPS:
            checks.append(passes(lines[i:], held))
            break
        else: raise ValueError('a tag filter condition not known here: %s' % line)
    checks = [c for c in checks if c is not None]
    if not checks: return None
    return GROUPS[lines[0].removeprefix('NOT ')](checks) != lines[0].startswith('NOT ')


def shared_filters(game):
    """the tag filters other filters name, by name"""
    return {game.name(r): next((v for v in fields(game.node(r)).values() if v and v[0] == 'f'), None) for r in game.of_class('TETagFilterResource')}


class Factions:
    def __init__(self, game, texts, old, dump, pictures):
        self.game, self.texts, self.T = game, texts, alltexts.Texts(game, texts)
        self.old, self.dump, self.pictures = old, dump, pictures
        self.out, self.warn, self.templates = [], [], {}
        self.classed = {}
        for r in game.raw: self.classed.setdefault(game.cls(r), []).append(r)
        self.shared_filters = shared_filters(game)

    def of(self, cls): return self.classed.get(cls, [])

    def f(self, rid): return fields(self.game.node(rid))

    def order(self, rid, field='Display Order'): return int(value(self.f(rid).get(field)) or 0)

    def text(self, rid, field):
        """a resource's text in the site's format, None where it has none"""
        mid = msgid(self.f(rid).get(field) or ('o', None, []))
        if not mid or mid not in self.texts: return None
        t = re.sub(r'<<c:(.*?)>>', r'\1', self.T.link_text(rid, field) or '')
        t = alltexts.site_markup(t).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')
        return alltexts.site_links(mid.rsplit('@', 1)[0], t) or None

    def name(self, rid, field='Screen Name'): return bare(alltexts.plain_name(self.text(rid, field) or ''))

    def add(self, kind, rid, name, id_=None, **more):
        was = next((e for e in self.old if e['type'] == kind and (e['id'] == id_ if id_ else e.get('resid') == rid)), None)
        id_ = id_ or (was['id'] if was else re.sub(r'[^a-z0-9]+', '_', name.lower().replace("'", '')).strip('_'))
        if not was: self.warn.append('new: %s %s (%s)' % (kind, name, id_))
        icon = (was or {}).get('icon') or id_
        if icon not in self.pictures: self.warn.append('%s %s has no picture Icons/FactionCreation/%s.png' % (kind, name, icon))
        entry = {'type': kind, 'id': id_, 'resid': rid, 'name': name, 'icon': icon, **more}
        self.out.append({k: v for k, v in entry.items() if v})
        return self.out[-1]

    def affinity(self, node):
        """a Hero Affinities list as the site has it, a tag for each point"""
        out = []
        if node and node[0] == 'o': node = fields(node).get('Attributes')
        for v in (node[1] if node and node[0] == 'l' else []):
            a = refs(fields(v).get('Attribute'))
            tag = next((t for n, t in AFFINITIES.items() if a and self.game.name(a[0][1]).startswith(n)), None)
            if tag: out += ['<%s></%s>' % (tag, tag)] * int(value(fields(v).get('Value')) or 1)
        return ','.join(out)

    # ---- ruler types ----
    def rulers(self):
        mains = [r for r in self.of('THeroMainType') if value(self.f(r).get('Display in Faction Creation')) != 'false']
        for cat in sorted(self.of('THeroMainTypeCategory'), key=lambda r: self.order(r, 'DisplayOrder')):
            types = sorted((r for r in mains if value(self.f(r).get('Category Name')) == value(self.f(cat).get('Category Name'))),
                           key=lambda r: (self.order(r, 'Display order'), r))
            if not types: continue    # an usurper's
            name = self.name(cat, 'ScreenNameLink')
            self.add('Ruler Origin', cat, name, DLC=dlc_of(self.game, cat), description=self.text(cat, 'ScreenDescriptionLink'))
            self.templates[name] = {i for t in types for n, i in refs(self.f(t).get('Lord Type Template'))}
            if len(types) > 1:
                for t in types:
                    self.add('SubType', t, self.name(t), requirement=name, DLC=dlc_of(self.game, t), description=self.text(t, 'Screen Description'))
            elif msgid(self.f(types[0]).get('Equipment Selection Header') or ('o', None, [])) == SELECT_TYPE: self.dragons(types[0], name)

    def dragons(self, main, ruler):
        """a dragon is known by the skill its three loadouts start with (Base Dragon - Astral)"""
        template = refs(self.f(main).get('Lord Type Template'))[0][1]
        unlock = refs(self.f(template).get('Unlock Property'))[0][1]
        perks = [p for r in self.of('TPropertyUnlockSettings') if unlock in [i for n, i in refs(self.f(r).get('Property'))]
                 for n, p in refs(self.f(r).get('Hero Loadouts')) if p in self.game.raw]
        claws = {}
        for p in perks: claws.setdefault(tuple(i for n, i in refs(self.f(p).get('Hero Skills'))), []).append(p)
        for p, *others in claws.values():
            f = self.f(p)
            givers = [i for n, i in refs(f.get('Side Properties')) if i in self.game.raw and self.game.cls(i) == 'TSideAffinityGiverProperty']
            affinity = ','.join(filter(None, (self.affinity(self.f(i).get('Affinities')) for i in givers)))
            if not affinity: self.warn.append('%s: no affinity' % self.game.name(p))
            self.add('SubType', p, self.name(p).split(' - ')[0], requirement=ruler, DLC=dlc_of(self.game, p), affinity=affinity,
                     description=self.one_of([self.text(i, 'Screen Description Link') for i in (p, *others)]))
        if not claws: self.warn.append('%s: no types' % ruler)

    def one_of(self, texts):
        """the loadouts' texts as one: they differ in one bullet, the claw, any of which may be chosen"""
        bullets = [re.findall(r'<bullet>.*?</bullet>', t) for t in texts]
        differ = [i for i, b in enumerate(zip(*bullets)) if len(set(b)) > 1]
        if len({len(b) for b in bullets}) != 1 or len(differ) != 1:
            self.warn.append('loadouts that differ in more than one bullet: %s' % texts[0])
            return texts[0]
        claws = [b[differ[0]][len('<bullet>'):-len('</bullet>')] for b in bullets]
        return texts[0].replace(claws[0], '%s or %s' % (', '.join(claws[:-1]), claws[-1]), 1)

    # ---- cultures, forms ----
    def giver(self, kind, rid, **more):
        f = self.f(rid)
        return self.add(kind, rid, self.name(rid), DLC=dlc_of(self.game, rid), affinity=self.affinity(f.get('Hero Affinities')), **more,
                        bio=self.text(rid, 'Bio Description'), lore=self.text(rid, 'Lore'), description=self.text(rid, 'Description'))

    def cultures(self):
        subs = dict(subculture_givers(self.game))
        givers = self.of('TFactionPropertyGiver')
        for c in sorted((r for r in givers if value(self.f(r).get('Type')) == 'Culture'), key=lambda r: (-self.order(r), r)):
            name = self.giver('Culture', c)['name']
            for s in subs.get(c, []): self.giver('SubCulture', s, requirement=name)
        for r in sorted((r for r in givers if value(self.f(r).get('Type')) in (None, 'Form')), key=lambda r: (-self.order(r), r)):
            self.giver('Skin', r)

    # ---- classes ----
    def classes(self):
        for r in sorted(self.of('THeroArchetype'), key=self.order):
            f = self.f(r)
            if not refs(f.get('Hero Skill Tree')) or refs(f.get('Real Archetype Link')): continue    # as heroskills.hero_trees
            concept = re.search(r'\{GLOBAL\.(\w+)', self.texts.get(msgid(f.get('Screen Name Hyperlink') or ('o', None, [])) or '', '')
                                ) or re.search(r'hyperlink,GLOBAL\.(\w+)', self.text(r, 'Screen Name Hyperlink') or '')
            held = self.T.globals.get(concept.group(1)) if concept else None
            description = self.text(held[1], 'Description String') if held and held[0] == 'res' else None
            if not description: self.warn.append('%s: its concept has no text' % self.game.name(r))
            entry = self.add('Class', r, self.name(r), DLC=dlc_of(self.game, r), description=description or self.text(r, 'Screen Description'))
            for ruler in (e for e in self.out if e['type'] == 'Ruler Origin'):
                barred = {self.allows(self.f(t).get('Archetype TagFilter Link'), set(tags(f.get('Tags')))) is False for t in self.templates[ruler['name']]}
                if barred == {True}:
                    entry.setdefault('incompatible', []).append({'name': ruler['name']})
                    ruler.setdefault('incompatible', []).append({'name': entry['name']})
                elif True in barred: self.warn.append('%s: a class of some types of the %s only' % (entry['name'], ruler['name']))

    # ---- readings ----
    def readings(self):
        found, warn = prophecies.build(self.game, self.texts, self.T)
        self.warn += warn
        quests = {self.game.name(r): r for r in self.of('TQuestResource')}
        society = {alltexts.plain_name(self.name(r)): r for r in self.of('TRaceTrait')}
        for vision, title in VISIONS.items():
            if title not in society: self.warn.append('no trait %s' % title)
            for affinity, tag in AFFINITIES.items():
                id_ = 'vision_of_%s_%s' % (vision, affinity.lower())
                if id_ not in found: continue
                quest = found[id_]['quest']
                rid = quests[quest]
                name = alltexts.plain_name(self.texts.get(found[id_]['name'], ''))
                points = next((int(m[1]) for line in found[id_].get('start', []) for m in [READING.search(line.get('html') or self.T(line['text']))]
                               if m and m[2] == affinity), 0)
                if not points: self.warn.append('%s: no affinity among its first lines' % id_)
                self.add('SubSociety', rid, name, id_=id_, requirement=title, DLC=dlc_of(self.game, rid),
                         affinity=','.join(['<%s></%s>' % (tag, tag)] * (points or 1)))
        for id_ in found:
            if not any(e['id'] == id_ for e in self.out): self.warn.append('%s: a reading of no Vision known here' % id_)

    # ---- what can't go together ----
    def allows(self, node, held): return allows(self.shared_filters, node, held)

    def incompatible(self):
        """{'form_groups', 'incompatible'} of TraitExtras.json, and each culture's and sub-culture's list"""
        entry_of, trait_of = {}, {}
        for r in self.of('TRaceTrait'):
            f = self.f(r)
            if value(f.get('Is Enabled')) == 'false' or value(f.get('Type')) == 'Council': continue
            name, icon = self.name(r), next((i for n, i in refs(f.get('Icon Link'))), None)
            found = [t for t in self.dump if t['type'] != 'destiny' and t['id'] and bare(t['name']) == name]
            entry = next((t for t in found if t['icon'] == icon), found[0] if len(found) == 1 else None)
            if entry: trait_of[r], entry_of[entry['id']] = entry, r
            elif name: self.warn.append('%s (%s) is not in the dump' % (name, self.game.name(r)))
        things = {r: set(tags(self.f(r).get('Tags'))) for r in trait_of}
        givers = {e['resid']: e for e in self.out if e['type'] in ('Culture', 'SubCulture', 'Skin')}
        for r in givers: things[r] = set(tags(self.f(r).get('Tags')))
        group_of = {r: next((i for n, i in refs(self.f(r).get('Category')) if i in self.game.raw), None) for r in trait_of}
        pairs = set()
        for r in trait_of:
            f = self.f(r)
            others = {i for n, i in refs(f.get('Incompatible Categories'))}
            for o in trait_of:
                if o != r and group_of[o] in others: pairs |= {(r, o), (o, r)}
            for n, o in refs(f.get('Incompatible Race Traits')):
                if o in trait_of: pairs |= {(r, o), (o, r)}
            for o, held in things.items():
                if o != r and self.allows(f.get('Incompatible TagFilter'), held) is False: pairs |= {(r, o), (o, r)}
            for k in ('Incompatible Cultures', 'Incompatible Forms'):
                for n, o in refs(f.get(k)):
                    if o in givers: pairs |= {(r, o), (o, r)}
        # a sub-culture's that every other of its culture has is the culture's (Primal: no Adaptations)
        def named(r): return trait_of[r]['name'] if r in trait_of else givers[r]['name']
        def listed(names): return [{'name': n} for n in sorted(names, key=bare)]
        def shown(r):
            e = givers.get(r)
            return '%s: %s' % (e['requirement'], e['name']) if e and e['type'] == 'SubCulture' else named(r)
        lists = {}
        for a, b in pairs: lists.setdefault(a, set()).add(b)
        for r, e in givers.items():
            if e['type'] != 'Culture': continue
            subs = [s for s, x in givers.items() if x['type'] == 'SubCulture' and x['requirement'] == e['name']]
            both = set.intersection(*(lists.get(s, set()) for s in subs)) if subs else set()
            for o in both | {o for o in lists.get(r, set()) if o in trait_of}:
                lists.setdefault(r, set()).add(o)
                lists[o].add(r)
                for s in subs:
                    lists.get(s, set()).discard(o)
                    lists[o].discard(s)
        for r, e in givers.items():
            if lists.get(r): e['incompatible'] = listed(map(named, lists[r]))
        for t in self.dump:
            for i in t.get('incompatible_society_traits') or []:
                r = entry_of.get(t['id'])
                if r and t['enabled'] and i['name'] not in {named(o) for o in lists.get(r, ())}:
                    self.warn.append('%s: the dump says it can\'t go with %s, the game not' % (t['name'], i['name']))
        groups = {}
        for r, g in group_of.items():
            if g and trait_of[r]['type'] == 'form': groups.setdefault(g, []).append(r)
        return {'form_groups': [{'name': trait_of[groups[g][0]]['group_name'], 'one': all((a, b) in pairs for a in groups[g] for b in groups[g] if a != b)}
                                for g in sorted(groups, key=self.order)],
                'incompatible': {trait_of[r]['id']: listed(map(shown, lists[r])) for r in trait_of if lists.get(r)}}

    def build(self):
        self.rulers()
        self.cultures()
        self.classes()
        self.readings()
        extras = self.incompatible()
        for e in self.old:
            if not any(x['id'] == e['id'] for x in self.out): self.warn.append('gone: %s %s (%s)' % (e['type'], e['name'], e['id']))
        return self.out, extras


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
    texts = tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else '')
    read = lambda *path: json.load(open(os.path.join(site, 'Data', *path), encoding='utf-8-sig'))
    pictures = {os.path.splitext(n)[0] for n in os.listdir(os.path.join(site, 'Icons', 'FactionCreation'))}
    F = Factions(Game(cfg, acp), texts, read('GEN', 'FactionCreation.json'), read('EN', 'Traits.json'), pictures)
    entries, extras = F.build()
    head = {'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
            'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None}
    for name, data in (('FactionCreation.json', entries), ('TraitExtras.json', {**head, **extras})):
        with open(os.path.join(site, 'Data', 'GEN', name), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
            f.write('\n')
        print('%d %s -> Data/GEN/%s' % (len(entries if data is entries else extras['incompatible']), 'entries' if data is entries else 'traits', name))
    for w in F.warn: print('warning:', w)


if __name__ == '__main__':
    main()
