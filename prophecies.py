"""The Archon Prophecy's Visions, for an aow4db-style website's Prophecy tab (Empire menu): what each reading of a Vision
asks and what its completion gives, from the live game with the mod.

    python prophecies.py [--site PATH] [--acp MOD.acp | --no-mod]

Writes Data/GEN/Prophecies.json: {"vision_of_destiny_nature": {"quest": "Prophecy Trait Quest - Destiny of Nature: Quest",
"objectives": [{"text": msgid, "count": 500}, {"text": "QUESTOBJECTIVES@TEXT@INCREASE_EMPIRE_ATTRIBUTE_VALUE",
"html": "Increase Nature Affinity", "count": 8}], "rewards": [{"text": msgid}, {"text": msgid, "html": "All cities gain
<mana></mana> [hyperlink,GLOBAL.ManaConcept]Mana[/hyperlink] income equal to 50% of ..."}],
"granted": [{"name": msgid, "description": msgid}], "military_aid": [name id]}}, keyed by the site's ids of the
readings (FactionCreation.json's SubSociety entries: vision_of_<vision>_<affinity>). A text the event fills in with
values of its own has them in "html", written as alltexts.py writes all.json's (whose one text for all readings has the
values most of its resources type in: "+20%" for the Materium Shrine of Fulfilled Promise, whose event says +50%); the
others are all.json's, by their msgid. The site folder is --site, else config.json's "site"; the mod is --acp, else
the first .acp in the Mods folder.

A reading is a quest one of the Visions' opening events starts (Prophecy Trait Event - Visions of Destiny #01 -
Opening, of Promise, of Ruin; a button per affinity), its affinity the quest's icon's.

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


def predictions(node):
    """each prediction text of a script's actions, once, with its integer values: [(msgid, [value])]"""
    out, seen = [], set()
    for action in of_class(node, 'TTriggerData'):
        if 'PredictionType' not in fields(action): continue
        for p in of_class(action, 'TTriggerDataPrediction'):
            item = fields(p).get('Item')
            mid = msgid(fields(item).get('field_0')) if item else None
            if not mid or mid in seen: continue
            seen.add(mid)
            out.append((mid, [value(fields(n).get('Value')) for n in of_class(p, 'TTriggerDataIntegerPreset')]))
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


def build(game, texts):
    out, warn = {}, []
    filler = []

    def html(mid, values):
        """the text filled in with these values ({"{Percentage}": "50"}) and the rest as all.json has it"""
        if not filler: filler.append(Texts(game, texts))
        s = filler[0].fill(texts[mid], {'{%s}' % k: str(v) for k, v in values.items()}, mid)
        return site_markup(s).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')

    openings = sorted([r for r in game.of_class('TStoryEventResource') if OPENING.search(game.name(r))], key=game.name)
    for ev in openings:
        vision = OPENING.search(game.name(ev)).group(1).lower()
        quests = []
        for rid in linked(game.node(ev)):
            if rid in game.raw and game.cls(rid) == 'TQuestResource' and rid not in quests: quests.append(rid)
        for q in quests:
            f = fields(game.node(q))
            icon = ' '.join(n for n, _ in refs(f.get('Icon')))
            affinity = next((a for k, a in AFFINITY.items() if re.search(r'\b%s\b' % k, icon)), None)
            if not affinity:
                warn.append('%s: no affinity in its icon %r' % (game.name(q), icon))
                continue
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
            out['vision_of_%s_%s' % (vision, affinity)] = {'quest': game.name(q), 'objectives': objectives,
                                                           'rewards': rewards, 'granted': granted}
            if aid: out['vision_of_%s_%s' % (vision, affinity)]['military_aid'] = aid
    return out, warn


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
