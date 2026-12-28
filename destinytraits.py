"""What gives each destiny trait (a race's Mark) and what that asks, for the Destiny Traits page of an aow4db-style website,
read from the live game with a mod on top if one is given.

    python destinytraits.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/DestinyTraits.json:

    first_turns  the turns at a game's start without a race council event (the event type's cooldown, Duration - Min [New
                 Game], which locks)
    traits       {the trait's id in the dump (Data/EN/Traits.json): {
                   title    the event's title
                   needs    [text]: what must hold for it to come, in the site's format
                   text     [the event's texts]: header, lore and footer
                   options  [{text, notes: [{text, good}]}]: its choices, each with what it gives (good) and costs
                   also     [{title, story_realm, dlc}]: the other events that give it; story_realm: one of a story
                            realm, by the pack it is in}}

A destiny trait is a TRaceTrait of the Type Council that is enabled (Mark of the Judge and of the Boar are not), found in the
dump by its icon, as the dump has no resid. Its event is the story event of the type Race Council Event with a choice that
adds it (AddTrait); the game's own text calls it an event ("they approach the race keeper in an event, where it is decided
if this change will manifest into a destiny trait").

Needs: the conditions of the event's script, those its new turn event holds and those of the macros it calls, each worded by
its form (NEEDS) with the numbers the script has. One with a form not known here is warned of and left out, so a game update
that changes one shows. Left out on purpose: that the race doesn't have the trait yet, and Primal Bond's share of animals,
which the game works out the wrong way round (all units divided by the animals, at least 0.25: true whenever there are
animals at all); it is worded should the game put it right.

What the functions mean is read from the editor's (ResourceED.exe) own descriptions and code: NumOffensiveWars counts the
wars the player declared (with rulers: IncludeLords, with free cities: IncludeHouses); a resource's asset amount
(ResourceAssetGlobal, "Cost - High") is no fixed number but a flat base (Imperium's 65) with shares of the empire's income,
military and expansion value (cities) added, so the page says what it grows with. The council's recent battles are counted by a trigger of
their own, in a list of the last turns whose length is read from it.
"""
import argparse, datetime, json, os, re, struct, sys

import aow4diff, alltexts, script, tooltips
from ancientwonders import Effects, Story, link_of, macro_body, tree
from citytree import Game, fields, msgid, refs, value
from prophecies import linked, macro_predictions
from worldmap import UNIT_WORD, dlc_of

COUNCIL = 'Event.RaceCouncilEvent'      # the tag of the race council's event type
ROMAN = {'1': 'I', '2': 'II', '3': 'III', '4': 'IV'}
YOU = 'Player[StoryEvent, StoryEvent[This]]'
VARIABLE = re.compile(r"\w+\[Variable, VariableValue\[Name, VariablePool\[StoryEvent, StoryEvent\[This\]\], '(\w+)'\]\]")
RACE = 'Race[City, Structure[Iterator, 0]] == $EventRace'
# an event's names as its texts are worded here: the council speaks of the player's race
WORDS = {'EventUnit': 'chairman/chairwoman', 'EventRace': '(your race)', 'AnimalUnit': 'Animal', 'EventAnimalTopic': '(habits)'}
CONCEPT = {'Gold': 'GoldConcept', 'Mana': 'ManaConcept', 'Imperium': 'ImperiumConcept', 'Knowledge': 'KnowledgeConcept',
           'City Stability': 'CityStabilityConcept', 'Draft': 'UnitProductionConcept', 'Alignment': 'AlignmentConcept'}
GROWS = ' (%s grows with your income, army and cities)'


def link(concept): return '{GLOBAL.%s.Hyperlink}' % concept
def links(concept): return '<<m:%s>>' % link(concept)
def resource(name): return link(CONCEPT[name]) if name in CONCEPT else name


def at_least(n, one, many):
    return 'At least 1 %s' % one if n == '1' else '%s or more %s' % (n, many)


def at_most(n, one, many):
    return 'No more than %s %s' % (n, one if n == '1' else many)


def level(n):
    """an asset amount's name: "Cost - High" -> High"""
    names = json.load(open(os.path.join(aow4diff.HERE, 'schema_db.json'), encoding='utf-8'))['_enums']
    amounts = next(e for e in names.values() if e.get('35', '').startswith('Cost - '))
    return amounts[n].split(' - ')[-1]


def stored(m):
    per, turn = int(m[3]), 40
    return '%s %s stored, plus %d for each %s so far (%d on turn %d)' % (m[2], resource(m[1]), per, link('TurnConcept'),
                                                                        int(m[2]) + per * turn, turn)


def share(m):
    """a share of one count in another: always true where the smaller of the two divides the larger"""
    top, under, least = m[1], m[2], float(m[3])
    if (top, under) == ('NumUnits', 'NumAnimalUnits') and least <= 1: return ''
    if (top, under) == ('NumAnimalUnits', 'NumUnits'): return 'At least %d%% of your units are <hyperlink>Animal</hyperlink> units' % round(least * 100)


def wars(m):
    """a count of the lords and free cities the player is at war with, or on good terms with"""
    states = set(re.findall(r"'([^']*(?:Diplomatic State|Relation)[^']*)'", m[1]))
    if states == {'Player Diplomatic State - War', 'House Diplomatic State - War'} and m[2] == '>=':
        return at_least(m[3], link('WarConcept'), links('WarConcept')) + ' with rulers or %s' % links('IndependentCityConcept')
    if states == {'Player Diplomatic State - Defensive Pact', 'Player Diplomatic State - Alliance',
                  'Core Condition - House[It[0]] Relation => Cooperation '} and m[2] == '<=':
        return 'No more than %s on good terms with you: rulers with a %s or an %s, and %s better than %s (vassals too)' % (
            m[3], link('DefensivePactConcept'), link('DSAllianceConcept'), links('IndependentCityConcept'), link('IndependentCityNeutralConcept'))


def cities(m):
    """a count of the cities of the race that are the player's and not occupied, some with a Town Hall's tier"""
    parts = set(m[1].split(' and '))
    hall = re.search(r"Boolean\[HasProperty, Structure\[Iterator, 0\], 'Town Hall Tier (\d) - Base City Level - ID'\] == true", m[1])
    known = {'Boolean[IsCity, Structure[Iterator, 0]] == true', RACE,
             'Side[StructureOccupier, Structure[Iterator, 0]] == Side[Structure, Structure[Iterator, 0]]'}
    if parts - known - ({hall[0]} if hall else set()): return None
    one, many = (s % ' of your race' + (' with a Town Hall %s' % ROMAN[hall[1]] if hall else '') for s in (link('CityConcept') + '%s', links('CityConcept') + '%s'))
    return at_least(m[3], one, many) if m[2] == '>=' else at_most(m[3], one, many)


# a condition's form (script.py's text of it, the player as YOU and an event's variable as $Name) -> its words; '' is one
# left out on purpose, None one these words don't fit
NEEDS = [
    (r"Boolean\[HasTrait, Race\[Player, YOU\], '[^']*'\] != true", lambda m, game: ''),
    (r"Integer\[AccumulatedResourceGlobal, IncomeResourceType\['(\w+)'\], YOU\] >= Integer\[Add, (\d+), Integer\[Multiply, (\d+), Integer\[CurrentRound\]\]\]",
     lambda m, game: stored(m)),
    (r"Integer\[AccumulatedResourceGlobal, IncomeResourceType\['(\w+)'\], YOU\] >= Integer\[ResourceAssetGlobal, IncomeResourceType\['\1'\], YOU, (\d+)\]",
     lambda m, game: 'A %s amount of %s stored' % (level(m[2]), resource(m[1])) + GROWS % level(m[2])),
    (r"Integer\[PerTurnResourceGlobal, IncomeResourceType\['(\w+)'\], YOU\] >= Integer\[Divide, Integer\[ResourceAssetGlobal, IncomeResourceType\['\1'\], YOU, (\d+)\], .*\]",
     lambda m, game: 'A %s %s income' % (level(m[2]), resource(m[1])) + GROWS % level(m[2])),
    (r"Integer\[NumOffensiveWars, YOU, true, true\] == 0",
     lambda m, game: 'No ongoing %s that you declared on a ruler or a %s' % (link('WarConcept'), link('IndependentCityConcept'))),
    (r"Integer\[TurnsSinceLastBattle, YOU\] >= (\d+)", lambda m, game: 'No battle for %s %s' % (m[1], links('TurnConcept'))),
    (r"\$HasMetPlayers == true", lambda m, game: 'You have met another ruler'),
    (r"\$NumAncientWonders >= (\d+)", lambda m, game: at_least(m[1], link('AncientWonderConcept'), links('AncientWonderConcept')) + ' in your %s' % link('DomainConcept')),
    (r"\$NumAnimalUnits >= (\d+)", lambda m, game: at_least(m[1], *['<hyperlink>Animal</hyperlink> %s' % w for w in ('unit', 'units')])),
    (r"\$NumRecentBattles >= (\d+)", lambda m, game: at_least(m[1], 'battle', 'battles') + ' in the last %d %s' % (battle_turns(game), links('TurnConcept'))),
    (r"Float\[Divide, Float\[Integer, \$(\w+)\], Float\[Integer, \$(\w+)\]\] >= ([\d.]+)", lambda m, game: share(m)),
    (r"Integer\[Count, VariableList\[Condition, where (.*)\]\] (>=|<=) (\d+)", lambda m, game: wars(m)),
    (r"Integer\[CountPlayerCondition, YOU, where (.*)\] (>=|<=) (\d+)", lambda m, game: cities(m)),
]


def battle_turns(game):
    """how many turns the recent battles' list holds: the trigger that starts a new turn's entry drops the oldest while
    the list has more than n, so n + 1"""
    for r in game.of_class('TTriggerR'):
        if b'RECENT_BATTLES_LIST' not in game.raw[r]: continue
        for line in script.lines(fields(fields(game.node(r)).get('Trigger Settings')).get('Actions')):
            m = re.match(r"if Integer\[Count, .*'RECENT_BATTLES_LIST'\]\]\] > (\d+):", line)
            if m: return int(m[1]) + 1
    raise ValueError('no trigger keeps the recent battles')


def conditions(game, section):
    """a section's conditions as script.py's text, those of its macros and of the lists it holds too"""
    objs = fields(fields(section).get('Objects')).get('Objects')
    out = []
    for it in (objs[1] if objs and objs[0] == 'l' else []):
        if value(fields(it).get('Enabled')) == 'false': continue
        if script.is_list(it):
            out += conditions(game, it)
            continue
        i = link_of(it) if script.names(it)[2] == 'Macro' else None
        if not i:
            out.append(script.expr(it))
            continue
        if game.cls(i) == 'TTriggerMacroCondition': out += [script.expr(s) for s in macro_body(game, i)]
        for block in (k for k in script.children(it) if script.is_list(k)): out += conditions(game, block)
    return out


def needs(game, settings):
    """[(the condition's text, its words or None)]"""
    out = []
    for part in ('Events', 'Conditions'):
        for c in conditions(game, settings.get(part)):
            c = VARIABLE.sub(r'$\1', c).replace(YOU, 'YOU')
            words = None
            for form, word in NEEDS:
                m = re.fullmatch(form, c)
                if m:
                    words = word(m, game)
                    break
            out.append((c, words))
    return out


def adds_trait(game, node):
    """the race traits a script's AddTrait actions add"""
    return [i for n in tree(node) if n[0] == 'o' and n[1] == 'TTriggerData' and script.names(n)[2] == 'AddTrait'
            for i in [link_of(n)] if i]


def buttons_of(game, ev):
    listed = fields(fields(game.node(ev)).get('Buttons')).get('List')
    return [fields(b) for b in (listed[1] if listed and listed[0] == 'l' else [])]


def deeds(game, actions):
    """the Alignment a script's macros give or take: the values of the modifiers they add (Good Deed (Small): 10)"""
    out = []
    for i in filter(None, (link_of(n) for n in tree(actions) if n[0] == 'o' and n[1] == 'TTriggerData')):
        if i not in game.raw or game.cls(i) != 'TTriggerMacroAction': continue
        for s in macro_body(game, i):
            if script.names(s)[2] == 'AddAlignmentModifier':
                out += [int(value(fields(game.node(m)).get('Value'))) for m in linked(s) if m in game.raw and game.cls(m) == 'TAlignmentChannelModifier']
    return out


def notes(game, markup, actions, name_of):
    """what a choice gives and costs: its trait, the amounts of the macros it runs (as an Ancient Wonder's choices), and
    from the lines the game shows on its button the relations it costs and the unit it gives away"""
    out = [(True, 'Gains %s' % name_of[i]) for i in adds_trait(game, actions) if i in name_of]
    E = Effects(game)
    E.block(actions)
    out += [(False, 'Costs %s %s' % (lev, resource(r))) for r, lev in dict.fromkeys(map(tuple, E.costs))]
    for mid, values in macro_predictions(game, actions):
        if 'HOUSE_RELATION_COST' in mid and values:
            out.append((False, '%s %s with the %s of your race' % (values[0], link('IndependentCityRelationConcept'), links('IndependentCityConcept'))))
        elif mid == 'TRIGGER@EFFECT@UNIT_DESTROY': out.append((False, 'You lose the Animal'))
    out += [(n > 0, '%+d %s' % (n, resource('Alignment'))) for n in deeds(game, actions)]
    out += [(True, '%s %s' % (lev, resource(r))) for r, lev in dict.fromkeys(map(tuple, E.rewards))]
    return [{'text': markup(t), 'good': good} for good, t in out]


def build(game, T, dump):
    warn = []
    markup = lambda s: alltexts.site_markup(T.fill(s, {}))
    traits = {}
    for r in game.of_class('TRaceTrait'):
        f = fields(game.node(r))
        if value(f.get('Type')) != 'Council' or value(f.get('Is Enabled')) == 'false': continue
        icon = next((i for _, i in refs(f.get('Icon Link'))), None)
        entry = next((t for t in dump if t['type'] == 'destiny' and t['id'] and t['icon'] == icon), None)
        if entry: traits[r] = entry
        else: warn.append('%s is not in the dump' % game.name(r))
    name_of = {r: t['name'] for r, t in traits.items()}
    S = Story(T, '', WORDS)
    word = lambda link_: re.sub(r'EventUnit\s*(?=<eventColor>)', '', UNIT_WORD.sub(r'\1\2', S.text(link_)))
    keys = {r: struct.pack('<II', int(r[8:], 16), int(r[:8], 16)) for r in traits}
    out, first = {}, set()
    for ev in sorted(game.of_class('TStoryEventResource'), key=game.name):
        if not any(k in game.raw[ev] for k in keys.values()): continue
        given = {i for b in buttons_of(game, ev) for i in adds_trait(game, fields(b.get('Script')).get('Actions')) if i in traits}
        f = fields(game.node(ev))
        kind = next((i for _, i in refs(f.get('EventTypeLink')) if i in game.raw), None)
        council = kind and COUNCIL.encode() in game.raw[kind]
        title = re.sub(r'</?eventColor>', '', word(f['Text [Title]']))
        for r in given:
            e = out.setdefault(traits[r]['id'], {'title': None, 'also': []})
            if not council:
                e['also'].append({'title': title, 'story_realm': 'StoryRealm' in game.pack.get(ev, ''), 'dlc': dlc_of(game, ev)})
                continue
            if e['title']: warn.append('%s has more than one council event: %s' % (name_of[r], title))
            asked = needs(game, fields(f.get('Script')))
            for c, words in asked:
                if words is None: warn.append('%s: a condition not worded here: %s' % (title, c))
            cooldown = next((i for _, i in refs(fields(game.node(kind)).get('Cooldown'))), None)
            first.add(int(value(fields(game.node(cooldown)).get('Duration - Min [New Game]')) or 0) if cooldown else 0)
            e.update(title=title, needs=[markup(w) for c, w in asked if w],
                     text=[t for t in (word(f[k]) for k in ('Text [Body Header]', 'Text [Body Lore]', 'Text [Body Footer]') if f.get(k)) if t],
                     options=[{'text': word(b['Text Button']), 'notes': notes(game, markup, fields(b.get('Script')).get('Actions'), name_of)}
                              for b in buttons_of(game, ev)])
    for r, t in traits.items():
        if not out.get(t['id'], {}).get('title'): warn.append('no council event gives %s' % name_of[r])
    if len(first) > 1: warn.append('the council events start after different turns: %s' % sorted(first))
    return {'first_turns': max(first, default=0), 'traits': out}, warn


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
    with open(os.path.join(site, 'Data', 'EN', 'Traits.json'), encoding='utf-8-sig') as f: dump = json.load(f)
    data, warn = build(game, alltexts.Texts(game, texts), dump)
    out = os.path.join(site, 'Data', 'GEN', 'DestinyTraits.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'generated': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), 'build': aow4diff.build_label(cfg['game']),
                   'mod': os.path.splitext(os.path.basename(acp))[0] if acp else None, **data}, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d destiny traits -> %s' % (len(data['traits']), out))
    for w in warn: print('warning:', w)


if __name__ == '__main__':
    main()
