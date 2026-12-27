"""The Archon Prophecy's Visions, for an aow4db-style website's Prophecy tab (Empire menu): what each reading of a Vision
gives as it begins, asks and gives on completion, from the live game with the mod.

    python prophecies.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/Prophecies.json: {"vision_of_destiny_nature": {"name": "DLC@ARCHONPROPHECY@STORY_EVENT@...@TITLE",
"quest": "Prophecy Trait Quest - Destiny of Nature: Quest",
"start": [{"text": msgid, "html": "<eventColor>{PlayerLeader}</eventColor> gains +2 ..."}],
"objectives": [{"text": msgid, "count": 500}, {"text": "QUESTOBJECTIVES@TEXT@INCREASE_EMPIRE_ATTRIBUTE_VALUE",
"html": "Increase Nature Affinity", "count": 8}], "defenders": [[{"unit": resid, "count": 3}]] (Reclamation of Promise
alone), "rewards": [{"text": msgid}, {"text": msgid, "html": "All cities gain
<mana></mana> [hyperlink,GLOBAL.ManaConcept]Mana[/hyperlink] income equal to 50% of ..."}],
"granted": [{"name": msgid, "description": msgid}], "military_aid": [name id]}}, keyed by the site's ids of the
readings (FactionCreation.json's SubSociety entries: vision_of_<vision>_<affinity>). A text the event fills in with
values of its own has them in "html", written as alltexts.py writes all.json's (whose one text for all readings has the
values most of its resources type in: "+20%" for the Materium Shrine of Fulfilled Promise, whose event says +50%); the
others are all.json's, by their msgid. The site folder is --site, else config.json's "site"; the mod is --acp, else
the first .acp in the Mods folder.

A reading is a quest one of the Visions' opening events starts (Prophecy Trait Event - Visions of Destiny #01 -
Opening, of Promise, of Ruin; a button per affinity), its affinity the quest's icon's. Its name ("name") is the title of
the quest's Intro event, the only name the game gives it (the quest's own Name is empty, its buttons say "Follow the
golden branch towards the chanting."): Destiny of Nature, Desolations of Magic, Promise of Paradise (Order), Paradise,
Lost (Nature), Foundations of Paradise (Materium). The site gives the readings of upstream's FactionCreation.json these
names; upstream's own ("Visions of Destiny : Nature Affinity: Cultivators") are in no game text.

Start ("start", before "objectives"): the lines the reading's button and its quest's Intro event show, and those of the
macros they run (TTriggerMacroAction, as "Core Action: Affinity Reward - Nature +1"), what the reading gives as it
begins: its affinity ("{PlayerLeader.Name} gains +2 Order Affinity.", Vision of Promise and Ruin +1), Desolations of
Magic's "Gain 10 Mana per turn.", War's 20 Draft, Death's 5 Souls, Construction of Promise's 10 City Stability per
Magic Material, and the unit Conquest and Reclamation of Promise give ("You gain a {EventUnit.Name} of the
{EventRace.Name}.": a Paladin, a Glade Runner; the unit the script puts in EventUnit, linked by its DataStoreTag). Not
the Vision's offer of the path ("@INTRODUCTION@": "The Prophecy will set your {EventRace} on a path to Nature.", or why
a button is unavailable), nor the quest's acceptance. The event's names are left as the site's event texts leave them
({PlayerLeader}, {EventRace}).

Defenders ("defenders", after "objectives"): the armies the Intro event spawns, each list of its actions that spawn
one unit each, as [{"unit": resid, "count": n}]: Reclamation of Promise's ruins, a Fire Dragon with 3 Fire and 2 Bone
Wyverns, a Balor's, or a Horned God's, as a roll of 0 to 2 picks (RandomRuinSpawn).

Objectives: the quest's Objective Settings in order, each its Objective Description, else the text the quest's Intro
event's script gives it (Reclamation of Promise's "0/1 City Raised at the Ruins"), else the game's text for its kind
(QUESTOBJECTIVES@TEXT: increase_empire_attribute_value, "Increase {STR_Attribute}", the attribute's Screen Name; a
capture-heroes objective's capture_crypt, as its one use, Desolations of Death, is named), with its count where it has
one: Required Points, Required Value, Required Heroes, Num Operation Points.

Rewards: the lines the quest's Outro event shows (each of its actions' prediction texts, once), what the player reads
on completing it; a value the line asks for ("{Percentage}%") is the prediction's own, in the order the line asks for
them (the Materium shrine's +50%, the others' +20%; Age of War's Experience 50% faster).

Granted: the name and text of what the event gives that the lines only name: the unit properties of its Side
Property: Unit that a line links by their DataStoreTag ("All owned units gain [Mark of Nature]": the Marks of the
Visions of Destiny; not the Mark of Materium's Extra Retaliation, which the Mark's text tells of), the world crisis it
starts (Age of Magic, Age of Death).

Military aid: the Military Aid the event gives (TSideMilitaryAidBonusProperty), by its name's text id without "@NAME",
as unitextras.py names the units' (UnitExtras.json's military_aid): the units it drafts for the Rally of the Lieges. A
Vision of Destiny's reward line names them too, but the mod's lists are not its: Order's line names the Light Spirit,
Blessed Soul and Astra, its Military Aid with the mod Astra, Titan and Righteous Judge.
"""
import argparse, json, os, re, sys

import aow4diff, tooltips
from alltexts import Texts, site_markup
from citytree import Game, fields, refs, value, msgid

OPENING = re.compile(r'Prophecy Trait Event - Visions of (\w+) #01 - Opening$')
# a quest's icon -> the affinity in the site's ids
AFFINITY = {'Order': 'order', 'Chaos': 'chaos', 'Arcana': 'astral', 'Materium': 'materium', 'Nature': 'nature',
            'Shadow': 'shadow'}
# the game's text for an objective with none of its own, by its kind
KIND_TEXT = {'TQuestObjectiveIncreaseEmpireAttributeSettings': 'QUESTOBJECTIVES@TEXT@INCREASE_EMPIRE_ATTRIBUTE_VALUE',
             'TQuestObjectiveCaptureHeroesSettings': 'QUESTOBJECTIVES@TEXT@CAPTURE_CRYPT'}
COUNTS = ['Required Points', 'Required Value', 'Required Heroes', 'Num Operation Points']
# a placeholder the game fills from the event, not from the line's values
EVENT_KEYS = {'EventRace', 'EventCity', 'EventHouse', 'PlayerLeader'}
# the event's names a starting line asks for, left as the site's event texts leave them ("{PlayerLeader}"), not spaced
# as all.json's are ("Player Leader gains +1 Order Affinity.", "You gain a Event Unit of the Event Race.")
SCRIPT_NAMES = {'{PlayerLeader.Name}': '\0PlayerLeader\1', '{EventRace.Name}': '\0EventRace\1'}
# a quest's acceptance, which its intro event's button says, and the message of the Declare War macro the Conquest of
# Promise's intro runs for when the free city is a vassal ("you must instead declare war on their overlord")
START_SKIP = {'TRIGGER@TOOLTIP@ACCEPT_QUEST', 'DIPLOMACY@CONFIRM_DECLAREWAR@REFERENCED'}


def walk(node, fn):
    fn(node)
    if not node: return
    if node[0] == 'o':
        for (_, _, n) in node[2]: walk(n, fn)
    elif node[0] == 'l':
        for n in node[1]: walk(n, fn)


def of_class(node, cls):
    out = []
    walk(node, lambda n: out.append(n) if n and n[0] == 'o' and n[1] == cls else None)
    return out


def linked(node):
    """the resources a trigger script links, in order"""
    return [value(fields(n).get('ID')) for n in of_class(node, 'TTriggerDataResourceLinkEx')]


def presets(node):
    """the values a prediction passes its line, in order: integers, and numbers typed as strings (Desolations of Magic's
    "Gain {amount} Mana per turn." passes "10")"""
    out = []
    walk(node, lambda n: out.append(value(fields(n).get('Value') if n[1] == 'TTriggerDataIntegerPreset' else fields(n).get('String')))
         if n and n[0] == 'o' and n[1] in ('TTriggerDataIntegerPreset', 'TTriggerDataStringPreset') else None)
    return out


def predictions(node):
    """each prediction text of a script's actions, once, with its values: [(msgid, [value])]"""
    out, seen = [], set()
    for action in of_class(node, 'TTriggerData'):
        if 'PredictionType' not in fields(action): continue
        for p in of_class(action, 'TTriggerDataPrediction'):
            item = fields(p).get('Item')
            mid = msgid(fields(item).get('field_0')) if item else None
            if not mid or mid in seen: continue
            seen.add(mid)
            out.append((mid, presets(p)))
    return out


def macro_predictions(game, node, seen=None):
    """the prediction texts of a script and of the macros it runs, theirs after its own (a Vision of Promise's button runs
    "Core Action: Affinity Reward - Nature +1", whose line is "{PlayerLeader.Name} gains +1 Nature Affinity.")"""
    seen = set() if seen is None else seen
    out = predictions(node)
    for rid in dict.fromkeys(linked(node)):
        if rid in seen or rid not in game.raw or game.cls(rid) != 'TTriggerMacroAction': continue
        seen.add(rid)
        out += macro_predictions(game, game.node(rid), seen)
    return out


def items(script_list):
    """the actions of a TTriggerDataList"""
    inner = fields(fields(script_list).get('Objects')).get('Objects')
    return [n for n in (inner[1] if inner and inner[0] == 'l' else []) if n and n[0] == 'o']


def units_of(game, node):
    return [r for r in linked(node) if r in game.raw and game.cls(r) == 'TBaseUnitR']


def event_unit(game, node):
    """the unit a script puts in EventUnit, which "Core Action: Reward [EventUnit] of [EventRace]" gives: the smallest
    action naming that variable and one unit"""
    best = None
    for action in of_class(node, 'TTriggerData'):
        if not any(value(fields(v).get('Count')) == 'EventUnit' for v in of_class(action, 'TTriggerDataVariableNamePreset')): continue
        units = set(units_of(game, action))
        if len(units) == 1 and (best is None or size(action) < size(best[0])): best = (action, units.pop())
    return best[1] if best else None


def size(node):
    out = [0]
    walk(node, lambda n: out.__setitem__(0, out[0] + 1))
    return out[0]


def defenders(game, node):
    """the armies a script spawns: each list of actions that spawn one unit each, in the script's order, as
    [{"unit": resid, "count": n}] (Reclamation of Promise's ruins: one of three by a roll, RandomRuinSpawn 0 to 2)"""
    out = []
    lists = []
    walk(node, lambda n: lists.append(n) if n and n[0] == 'o' and n[1] == 'TTriggerDataList' else None)
    for script_list in lists:
        actions = items(script_list)
        per = [units_of(game, a) for a in actions]
        if not actions or any(len(u) != 1 for u in per): continue
        army = {}
        for (u,) in per: army[u] = army.get(u, 0) + 1
        out.append([{'unit': int(u, 16), 'count': n} for u, n in army.items()])
    return out


def script_texts(node):
    """the texts a script gives to the resources it names: {id: msgid}, of the smallest action naming one resource and
    a text (Reclamation of Promise's intro sets its objective's: a link to it and a TTriggerDataLocalizedStringTag)"""
    out = {}
    for action in of_class(node, 'TTriggerData'):
        if 'PredictionType' not in fields(action): continue
        ids = set(linked(action))
        tags = [value(fields(n).get('Tag')) for n in of_class(action, 'TTriggerDataLocalizedStringTag')]
        if len(ids) == 1 and tags and tags[0]: out.setdefault(ids.pop(), tags[0])
    return out


def screen_texts(game, rid):
    f = fields(game.node(rid))
    name = msgid(f.get('Screen Name') or f.get('Name'))
    description = msgid(f.get('Screen Description') or f.get('Description'))
    return {'name': name, 'description': description} if name and description else None


def title_of(game, rid):
    """an event's title, the msgid of its Text [Title]"""
    title = fields(game.node(rid)).get('Text [Title]')
    return msgid(fields(title).get('DEFAULT')) if title else None


def build(game, texts):
    out, warn = {}, []
    filler = []

    def html(mid, values, named=None):
        """the text filled in with these values ({"{Percentage}": "50"}, and named: {"{EventUnit.Name}": link}) and the
        rest as all.json has it"""
        if not filler: filler.append(Texts(game, texts))
        s = filler[0].fill(texts[mid], {**{'{%s}' % k: str(v) for k, v in values.items()}, **(named or {})}, mid)
        return site_markup(s).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')

    def unit_link(rid):
        """a link to the unit as the game's texts link units, by its DataStoreTag; the Glade Runner has none, and its
        link none either, which the site takes by its words"""
        f = fields(game.node(rid))
        name = texts.get(msgid(f.get('Screen Name') or f.get('Name')) or '', '')
        return '[hyperlink,GLOBAL.UNITS.%s]%s[/hyperlink]' % (value(f.get('DataStoreTag')) or '', name) if name else ''

    def start_lines(scripts, unit):
        """the lines a reading's button and its quest's intro event show, those of the macros they run too, but for
        the Vision's own offer of the path and the quest's acceptance"""
        out, seen = [], set()
        for node in scripts:
            for mid, values in macro_predictions(game, node):
                if mid in seen or mid not in texts or '@INTRODUCTION@' in mid or mid in START_SKIP: continue
                seen.add(mid)
                entry = {'text': mid}
                keys = [k for k in re.findall(r'\{(\w+)\}', texts[mid]) if k not in EVENT_KEYS]
                named = {k: v for k, v in SCRIPT_NAMES.items() if k in texts[mid]}
                if unit and '{EventUnit.Name}' in texts[mid]: named['{EventUnit.Name}'] = unit_link(unit)
                if (keys and values) or named: entry['html'] = html(mid, dict(zip(keys, values)), named)
                out.append(entry)
        return out

    openings = sorted([r for r in game.of_class('TStoryEventResource') if OPENING.search(game.name(r))], key=game.name)
    for ev in openings:
        vision = OPENING.search(game.name(ev)).group(1).lower()
        quests = []
        for rid in linked(game.node(ev)):
            if rid in game.raw and game.cls(rid) == 'TQuestResource' and rid not in quests: quests.append(rid)
        # the button that starts each quest: the reading's choice
        buttons = {}
        listed = fields(fields(game.node(ev)).get('Buttons')).get('List')
        for b in (listed[1] if listed and listed[0] == 'l' else []):
            script = fields(b).get('Script')
            for rid in linked(script): buttons.setdefault(rid, script)
        for q in quests:
            f = fields(game.node(q))
            icon = ' '.join(n for n, _ in refs(f.get('Icon')))
            affinity = next((a for k, a in AFFINITY.items() if re.search(r'\b%s\b' % k, icon)), None)
            if not affinity:
                warn.append('%s: no affinity in its icon %r' % (game.name(q), icon))
                continue
            intro = [game.node(eid) for _, eid in refs(f.get('Intro event'))]
            unit = next((u for u in (event_unit(game, n) for n in intro) if u), None)
            start = start_lines(([buttons[q]] if q in buttons else []) + intro, unit)
            if q not in buttons: warn.append('%s: no button of %s starts it' % (game.name(q), game.name(ev)))
            armies = [a for n in intro for a in defenders(game, n)]
            objectives = []
            set_by_script = {}
            for _, eid in refs(f.get('Intro event')): set_by_script.update(script_texts(game.node(eid)))
            for _, oid in refs(f.get('Objective Settings')):
                of = fields(game.node(oid))
                entry = {'text': msgid(of.get('Objective Description')) or set_by_script.get(oid) or KIND_TEXT.get(game.cls(oid))}
                if not entry['text'] or entry['text'] not in texts:
                    warn.append('%s: no text for %s' % (game.name(q), game.name(oid)))
                    continue
                attribute = refs(of.get('Required Attribute'))
                if attribute:
                    name = msgid(fields(game.node(attribute[0][1])).get('Screen Name'))
                    entry['html'] = html(entry['text'], {'STR_Attribute': texts.get(name, '')})
                count = next((value(of[k]) for k in COUNTS if of.get(k) and of[k][0] == 'v'), None)
                if count: entry['count'] = int(count)
                objectives.append(entry)
            rewards, granted, aid = [], [], []
            for _, oid in refs(f.get('Outro event')):
                node = game.node(oid)
                for mid, values in predictions(node):
                    entry = {'text': mid}
                    keys = [k for k in re.findall(r'\{(\w+)\}', texts.get(mid, '')) if k not in EVENT_KEYS]
                    if keys and values: entry['html'] = html(mid, dict(zip(keys, values)))
                    rewards.append(entry)
                for rid in dict.fromkeys(linked(node)):
                    if rid not in game.raw: continue
                    cls = game.cls(rid)
                    if cls == 'TSideUnitProperty':
                        named = {t for r in rewards for t in re.findall(r'GLOBAL\.PROPERTIES\.([A-Za-z0-9_]+)', texts.get(r['text'], ''))}
                        for _, pid in refs(fields(game.node(rid)).get('Unit Property Link')):
                            t = screen_texts(game, pid)
                            if t and value(fields(game.node(pid)).get('DataStoreTag')) in named: granted.append(t)
                    elif cls == 'TScriptedWorldCrisisResource':
                        t = screen_texts(game, rid)
                        if t: granted.append(t)
                    elif cls == 'TSideMilitaryAidBonusProperty':
                        name = msgid(fields(game.node(rid)).get('Name'))
                        if name: aid.append(name.rsplit('@', 1)[0])
            entry = {'name': next((title_of(game, eid) for _, eid in refs(f.get('Intro event')) if title_of(game, eid)), None),
                     'quest': game.name(q)}
            if not entry['name'] or entry['name'] not in texts: warn.append('%s: no title on its intro event' % game.name(q))
            if start: entry['start'] = start
            entry['objectives'] = objectives
            if armies: entry['defenders'] = armies
            entry.update(rewards=rewards, granted=granted)
            if aid: entry['military_aid'] = aid
            out['vision_of_%s_%s' % (vision, affinity)] = entry
    return out, warn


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
    out, warn = build(Game(cfg, acp), texts)
    with open(os.path.join(site, 'Data', 'GEN', 'FactionCreation.json'), encoding='utf-8-sig') as f:
        readings = {e['id'] for e in json.load(f) if e.get('type') == 'SubSociety'}
    for k in sorted(readings - set(out)): warn.append('the site\'s %s has no quest in the game' % k)
    for k in sorted(set(out) - readings): warn.append('%s (%s) is no reading of the site\'s' % (k, out[k]['quest']))
    path = os.path.join(site, 'Data', 'GEN', 'Prophecies.json')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
        f.write('\n')
    print('%d readings -> %s' % (len(out), path))
    for k, e in out.items():
        print('  %s: %d objectives, %d rewards, granted %s%s' % (k, len(e['objectives']), len(e['rewards']),
              ', '.join(texts.get(g['name'], g['name']) for g in e['granted']) or '-',
              '; military aid ' + ', '.join(e['military_aid']) if e.get('military_aid') else ''))
    for w in warn: print('  ', w)


if __name__ == '__main__':
    main()
