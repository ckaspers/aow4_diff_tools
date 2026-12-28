"""All of the game's texts for an aow4db-style website (Data/EN/all.json, and the concept tooltips in
Data/EN/concept_tooltips.json), read from the live game with a mod on top if one is given: every text the game's or the mod's own, filled in with the values of the resources that show it.

    python alltexts.py --site PATH [--acp MOD.acp | --no-mod] [--dry-run]

all.json holds a text "<id>@<FIELD>" as {"id": <id>, "<field>": text}, one entry per id, sorted by id; an id that
starts with DLC@ also has "DLC": its second part. Texts the game no longer has stay as they are, as pages may still
look them up. Run it after copying a new DUMPALL dump into the website.

How a text is written for the site:
    {GLOBAL.XConcept.Hyperlink}, {GLOBAL.XConcept}   the concept's own Hyperlink text ("[gold/] [hyperlink,...]Gold[/hyperlink]")
    {GLOBAL.XConcept.Name}                           its Title
    {GLOBAL.PROPERTIES.TAG.Hyperlink} (UNITS, ...)   [hyperlink,GLOBAL.PROPERTIES.TAG]<the Screen Name of the resource tagged TAG>[/hyperlink]
                                                     (of several, the game's: Texts.in_group)
    {LOC.MSGID}                                      that text
    {key}                                            the value typed into the text link, else <eventColor>{key}</eventColor>
    {TAG>Field}, {TAG>AREA>Radius}                   the field of the resource with that DataStoreTag (or its default) when
                                                     it holds one clear number, as the game shows it, else
                                                     <eventColor>{TAG>Field}</eventColor>. Names the editor shows otherwise
                                                     are in STORED_AS; {TAG>ResolvedX} is X as a percentage (Multiplier
                                                     1.1: 10, Critical Chance Bonus 0.2: 20, Strength 9: 90)
    [bulletlist][bullet/]...[/bulletlist]           <bulletlist><bullet>...</bullet></bulletlist>, nested lists inside their bullet
    [br/] [gold/]                                    <br> <gold></gold>
    <<m:text>>                                       its plural, or one after a 1 ("1 [turn/] <<m:Turn>>")
    1 Turns, 3 Turn (a link the game counts)         1 Turn, 3 Turns: a number decides the form (agree)
    words the game leaves without a link             linked by the site where SITE_LINKS says ("Advanced Work Camp")
The GLOBAL names are the keys of the game's tooltip libraries (TEDataStoreResource: "Tooltip Global Library", ...).
A text several resources show with different values takes the values most of them have; a key those leave out
and nothing else fills takes the value another of them types in.
"""
import argparse, collections, decimal, json, os, re, sys

import aow4diff, decode, tooltips
from citytree import Game, fields, refs, value, msgid

CONCEPT = 'TDefaultGameConceptDescriptionResource'
# a typed-in value: no GLOBAL./LOC., no data store path, no markup
TYPED = re.compile(r'\{(?!GLOBAL\.|LOC\.)[^{}<>\[\]]+\}')
KEY = re.compile(r'\{[^{}<\[\]]+\}')    # not "{<hp></hp>}": the site names that concept itself
TOKEN = re.compile(rb'[A-Za-z0-9_@]{3,}')
# a name of the game's in a link: letters, digits and _, but a few have more in them ({GLOBAL.PactOfVassalageLvl-1Concept},
# {GLOBAL.SPECIAL_OPERATIONS.ARCTICA'S_ICE_AGE})
NAMED = r"[^{}\[\]<>.,\s]+"
# the fields a resource has its name in: an item's is Screen Name Link (a dragon's first claw, ASTRAL_DRAGON_CLAW_ITEM: Dragon Claw)
NAME_FIELDS = ('Screen Name', 'Name', 'Title String', 'ScreenName', 'Screen Name Link')
# words a text of the game names without a link, linked by the site to the resource with that DataStoreTag (whose
# tooltip build_grouped makes), as the game links others: Mercantile Barony's Outposts "gain access to an Advanced
# Work Camp upgrade", the Improved Work Camp (OUTPOST_EXTRACTION_CAMP), which no text of the game links. Or words the
# game links to something else than it means: Moon and Shadow's friendly units "Gain 3 Evasion", stacks of the Evasion
# status, which the game links to the Evasion concept (a bonus in %, "+10% Evasion", as the other texts linking it have)
SITE_LINKS = {
    'DLC@SILVERSEAS@CULTURE_MERCANTILE@MERCANTILE_BARONY':
        {'Advanced Work Camp': 'GLOBAL.STRUCTURE_UPGRADES.OUTPOST_EXTRACTION_CAMP'},
    'DLC@SECRETSOFTHEARCHMAGES@ABILITIES_WILDLIFE@ABILITY07': {'Evasion': 'GLOBAL.PROPERTIES.EVASION'},
}
def site_links(id_, text):
    """text, the entry id_'s, with SITE_LINKS' words linked: a link of the game's on them goes to the site's resource"""
    for words, key in SITE_LINKS.get(id_, {}).items():
        if '[hyperlink,%s]' % key in text: continue
        linked = re.compile(r'\[hyperlink,[^\]]*\]%s\[/hyperlink\]' % re.escape(words))
        link = '[hyperlink,%s]%s[/hyperlink]' % (key, words)
        text = linked.sub(lambda m: link, text) if linked.search(text) else text.replace(words, link)
    return text
# how the game shows a field's number. It writes no sign of its own: its texts do ("+{...}%", "-{...}%")
def whole(d): return d
def absolute(d): return abs(d)
def percent(d): return abs(d) * 100
def changed_by(d): return abs(d - 1) * 100    # a multiplier: 1.1 is +10%, 0.75 is -25%
def missing(d): return (1 - d) * 100          # "units below 60% health": Min Health Missing 0.4
def tenfold(d): return d * 10                 # a resistance check's Strength 9 is a base 90% chance
def across(d): return d * 2 + 1               # a line's width, its Added radius on both sides


# a data store path's field names the editor names otherwise (without spaces, lower case), and how the game shows them
STORED_AS = {'radius': ('addedradius', whole), 'width': ('addedradius', across),
             'maxdistance': ('maxjumpdistance', whole), 'maxjumps': ('maxnumjumps', whole),
             'regen': ('hitpointsregeneration', whole), 'sightrange': ('sightrangebonus', whole),
             'sensorrange': ('sensorrangebonus', whole), 'turnstilres': ('turnstilresurrection', whole),
             'pointstogive': ('operationpointstogive', whole), 'numtargets': ('numberoftargets', whole),
             'randomhexes': ('amountofrandomhexes', whole), 'xp': ('xptogive', whole),
             'minheal': ('minamounttoheal', whole), 'maxheal': ('maxamounttoheal', whole),
             'boostperunit': ('healingboostperunit', whole),
             'moralechangeabsolute': ('moralechange', absolute), 'health': ('healamount', whole),
             'resolvedstrength': ('strength', tenfold), 'resolvedmaxhealth': ('minhealthmissing', missing),
             'successmultiplier': ('successeffectmultiplier', whole), 'negativechange': ('negativeeffectchange', absolute),
             'resolvedmultiplier': ('multiplier', changed_by),
             'resolveddamagemultiplier': ('damagemultiplier|damagemultiplierperunit', changed_by),
             'resolvedhealingmultiplier': ('healingmultiplier', changed_by),
             'resolvedpenaltymultiplier': ('penaltymultiplier', changed_by),
             'resolvedcritchancebonus': ('criticalchancebonus', percent),
             'resolvedfumblechancebonus': ('fumblechancebonus', percent),
             'resolvedhitpoints': ('hitpointstorestore', percent),
             'resolvedhealthproportion': ('healthproportionregained', percent),
             'resolveddamagereflected': ('damageamountreflected', percent),
             'resolvedproportionheal': ('proportiontoheal', percent),
             'resolvedhitpointsregained': ('hitpointproportionregained', percent),
             'resolvedregenmultiplier': ('hitpointsregenerationmultiplier', percent)}
# a value per income type, the one that is not zero: an upkeep modifier's Upkeep Modifiers and Flat Upkeep
STORED_PER_INCOME = {'resolvedupkeepmodifier': ('Upkeep Modifiers', percent), 'flatupkeep': ('Flat Upkeep', whole)}
# the schema has no fractional defaults: these are left out of the resources that keep them, the game's texts show them
FLOAT_DEFAULTS = {'TTacticalPositionResurrectUnitEffect': {'hitpointstorestore': '0.5'},
                  'TReduceHealthLossPenaltyProperty': {'penaltymultiplier': '0.5'}}
# a field of a resource the one with the tag links to (a move setting override's Very Fast Movement Settings)
STORED_IN_LINK = {'tacticalmovepoints': 'Move Settings Link'}
KEY_LIMIT = 64    # the game keeps this much of a text's key: "{ASCENSION_..._DAMAGE_MODIFIER>ResolvedMu}"
def needs_resource(s):
    """whether a text has values only the resources showing it can give: typed-in ones, or a data store path
    whose tag several resources share"""
    return bool(TYPED.search(s) or re.search(r'\{[A-Za-z0-9_]+>', s))


def all_refs(node):
    """every (name, id) a decoded resource refers to"""
    out = []
    def walk(n):
        if not n: return
        if n[0] == 'r': out.append((n[1], n[2]))
        elif n[0] == 'o':
            for (l, o, v) in n[2]: walk(v)
        elif n[0] == 'l':
            for x in n[1]: walk(x)
    walk(node)
    return out


def spaced(name):
    """"EventHouse" -> "Event House", as upstream wrote a script's text variables"""
    return re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', name)


BULLET_TAG = re.compile(r'(<bulletlist>|\[bulletlist\]|</bulletlist>|\[/bulletlist\]|<bullet>|\[bullet/\]|</bullet>)', re.I)


def rebuild_lists(text):
    """the same rules as RebuildBulletLists in the site's Data/Builder.js: a bullet runs until the next bullet of its
    list, its own closing tag or the list's end, a list opened inside a bullet stays in it, a closing tag straight
    after an opening one is dropped"""
    if 'bullet' not in text.lower(): return text
    out, open_, fresh = [], [False], False
    for part in BULLET_TAG.split(text):
        if not part: continue
        tag = part.lower() if BULLET_TAG.fullmatch(part) else None
        if tag is None:
            if fresh and not part.strip(): continue
            out.append(part.lstrip() if fresh else part)
        elif tag in ('<bulletlist>', '[bulletlist]'):
            out.append('<bulletlist>'); open_.append(False); fresh = True
            continue
        elif tag in ('</bulletlist>', '[/bulletlist]'):
            if len(open_) == 1: continue
            if open_[-1]: out.append('</bullet>')
            out.append('</bulletlist>'); open_.pop()
        elif tag in ('<bullet>', '[bullet/]'):
            if open_[-1]: out.append('</bullet>')
            out.append('<bullet>'); open_[-1] = True; fresh = True
            continue
        else:
            if fresh: continue
            if open_[-1]: out.append('</bullet>')
            open_[-1] = False
        fresh = False
    while True:
        if open_[-1]: out.append('</bullet>')
        if len(open_) == 1: break
        out.append('</bulletlist>'); open_.pop()
    return ''.join(out).replace('<bullet></bullet>', '')


def style_tags(s):
    """the game's style tags as the site's: [helpcolor], [abilityblue]Rare[/abilityblue], [tooltipHeader]... (styled
    in the site's style.css)"""
    s = re.sub(r'\[(/?\w+color)\]', r'<\1>', s, flags=re.I)
    return re.sub(r'\[(/?)(white|abilityblue|abilityred|fireCol|xpCol|runicfont|lorefont|lorefontsize|tooltipHeader)\]',
                  r'<\1\2>', s)


IRREGULAR = {'hero': 'heroes', 'thief': 'thieves', 'willthief': 'willthieves', 'fey': 'fey', 'undead': 'undead'}
NO_PLURAL = '\2'    # left after a name the game marks ^ns or ^p, until the plural forms are made
TITLES = {'Rally of the Lieges'}    # a name the game asks the plural of that has none


def plural_word(w):
    """the English plural of one word, keeping its capital ("City" -> "Cities", "hex" -> "hexes")"""
    low = w.lower()
    if low in IRREGULAR: p = IRREGULAR[low]
    elif low.endswith('s'): return w                  # already plural ("Syrons", "Lieges")
    elif re.search(r'[^aeiou]y$', low): p = low[:-1] + 'ies'
    elif re.search(r'(x|z|ch|sh)$', low): p = low + 'es'
    else: p = low + 's'
    return w[0] + p[1:] if w[:1].isupper() else p


def plural(phrase):
    """the plural of a name or of a link's text: its last word, or the one before "of" ("Beacon of Unity" ->
    "Beacons of Unity"). A name the game marks as plural or as not to be pluralized (^p, ^ns: "Astral Echoes",
    "Arcanium Ore") stays as it is, as does a value left for play."""
    def one(text):
        if NO_PLURAL in text or re.search(r'\^\w*[ps]\b', text) or '\0' in text: return text
        if text.strip() in TITLES: return text
        if ' of ' in text: m = re.match(r'^(.*?)(\w+)( of .*)$', text)
        else: m = re.match(r'^(.*?)(\w+)(\W*)$', text)
        return m.group(1) + plural_word(m.group(2)) + m.group(3) if m else text
    if '[hyperlink,' in phrase:
        return re.sub(r'(\[hyperlink,[^\]]*\])(.*?)(\[/hyperlink\])', lambda m: m.group(1) + one(m.group(2)) + m.group(3),
                      phrase, count=1)
    return one(phrase)


def singular(phrase):
    """the singular of a plural that plural() makes ("Turns" -> "Turn", "Negative Status Effects" -> "Negative Status
    Effect", "Beacons of Unity" -> "Beacon of Unity"); a phrase that is none stays as it is ("Turn", "Status")"""
    m = re.match(r'^(.*?)(\w+)( of .*)$', phrase) if ' of ' in phrase else re.match(r'^(.*?)(\w+)(\W*)$', phrase)
    if not m or re.search(r'(ss|us|is)$', m.group(2)): return phrase
    w = m.group(2)
    for one in [k for k, v in IRREGULAR.items() if v == w.lower() and k != v] + [w[:-3] + 'y', w[:-2], w[:-1]]:
        one = w[0] + one[1:] if w[:1].isupper() and one else one
        if len(one) > 1 and not one.endswith('s') and plural_word(one) == w: return m.group(1) + one + m.group(3)
    return phrase


# the links the game counts: those its texts ever ask the plural of ("<<m:{GLOBAL.TurnConcept.Hyperlink}>>"). A
# number before one says its form, "1 Turn", "3 Turns", where the game's texts write one form for any number
# ("for {duration} <<m:{GLOBAL.TurnConcept}>>"). Gold, Fire Damage and the like the game never counts
COUNTED = set()


def learn_counted(texts):
    COUNTED.update(re.findall(r'<<m:\s*\{(GLOBAL\.[^{}]+?)(?:\.Hyperlink|\.Name)?\}>>', '\n'.join(texts.values())))
    COUNTED.discard('GLOBAL.CriticalHitConcept')    # "+10 Critical Hit Chance": the number is a percentage, no count


# a number, an icon maybe, and a link: "1 <turn></turn> [hyperlink,GLOBAL.TurnConcept]Turns[/hyperlink]"; not the
# second of "0/2"
COUNT = re.compile(r'(?<![\w./])([+-]?\d+(?:\.\d+)?)(\s*(?:<(\w+)></\3>\s*)?'
                   r'\[hyperlink,(GLOBAL\.[^\]]+)\](?:<(\w+)></\5>\s*)?)([^\[\]<]+?)(\[/hyperlink\])')
# a number that is no count: a tier ("Tier 1 Units", "tier 4 and 5 Dragon Units")
NOT_A_COUNT = re.compile(r'(?i)\b(?:tier|rank|level)\s+(?:\d+\s*(?:and|or|to|-|,)\s*)?$')
# a link that describes the noun after it, which the number counts: "a 3 Turn cooldown", "3 Tentacle units", "the 7
# City hexes", "0/2 Magic Material Sets", "Dragon [hyperlink,...]Units"
DESCRIBES = re.compile(r'\s*(?:\[hyperlink|[A-Z]|(?:units?|hex(?:es)?|capacity|cooldown|regeneration|income|upkeep|cost|'
                       r'bonus|duration|limit|range)\b)')


def agree(s):
    """a counted link takes the form of the number before it"""
    def one(m):
        if m.group(4) not in COUNTED or NOT_A_COUNT.search(s, 0, m.start()) or DESCRIBES.match(s, m.end()):
            return m.group(0)
        words = singular(m.group(6))
        if abs(float(m.group(1))) != 1: words = plural(words)
        return m.group(1) + m.group(2) + words + m.group(7)
    return COUNT.sub(one, s)


def many(s):
    """the game's plurals ("<<m:{GLOBAL.CityConcept.Hyperlink}>>": Cities), but one after a count of one ("1 [turn/]
    <<m:Turn>>")"""
    def one(m):
        n = re.search(r'(?<![\w./])[+-]?1\s*(?:\[[\w-]+/\]\s*|<(\w+)></\1>\s*)?$', s[:m.start()])
        if n and not NOT_A_COUNT.search(s, 0, n.start()): return m.group(1)
        return plural(m.group(1))
    return re.sub(r'<<m:(.*?)>>', one, s)


def site_markup(s):
    # the game's own slip: "[hyperlink.RoutingConcept.HeroConcept]<<Routed>>[/hyperlink]" (Immortals)
    s = re.sub(r'\[hyperlink\.(\w+)(?:\.\w+)*\]', r'[hyperlink,GLOBAL.\1]', s)
    s = many(s)
    s = re.sub(r'<<([^<>:]*)>>', r'\1', s)     # a plain form: "<<Routed>>"
    s = s.replace(NO_PLURAL, '')
    s = re.sub(r'\^[A-Za-z]+', '', s)          # grammar marks: "Meds^z", "Arcanium Ore^ns"
    s = rebuild_lists(s.replace('[br/]', '<br>').replace('\n', '<br>'))
    s = s.replace('</bulletlist><br>', '</bulletlist>')    # a list already ends its line
    s = re.sub(r'\[([\w-]+)/\]', r'<\1></\1>', s)  # icons: [gold/] -> <gold></gold>, [devotion-1/]
    s = style_tags(s)
    # a link's text starts at its first word (the game's Combat Casting Point link opens with a space)
    s = re.sub(r'(\[hyperlink,[^\]]*\])\s+', r'\1', s)
    # an icon before a link, spaced as everywhere else ("[minorcity/][hyperlink,...]Free City")
    s = re.sub(r'(<([\w-]+)></\2>)(\[hyperlink,)', r'\1 \3', s)
    # an icon the text puts before a link that brings the same one ("3 [turn/] {GLOBAL.TurnConcept.Hyperlink}")
    s = re.sub(r'(<([\w-]+)></\2>)\s*(\[hyperlink,[^\]]*\])?\s*<\2></\2>', lambda m: m.group(1) + (' ' + m.group(3) if m.group(3) else ''), s)
    # the game draws an icon with room around it, the site does not: "+2 <allegiance></allegiance> Allegiance",
    # not "+2<allegiance></allegiance>Allegiance" (Void Stones)
    s = re.sub(r'([0-9%])((?:\[hyperlink,[^\]]*\])?<([\w-]+)></\3>)',
               lambda m: m.group(0) if m.group(3).lower() in NOT_ICONS else m.group(1) + ' ' + m.group(2), s)
    s = re.sub(r'(<([\w-]+)></\2>)(?=[A-Za-z])', lambda m: m.group(1) + ('' if m.group(2).lower() in NOT_ICONS else ' '), s)
    return agree(s)


NOT_ICONS = {'br', 'bullet', 'bulletlist'}


# how far from a text's own resources the one with a tag it names is looked for: an enchantment spell's text reaches
# its Chilled check through targeter, effect, side property, unit upgrade, group, modifier property and modifier
NEAREST_DEPTH = 9

# what each library of {GLOBAL.<library>.<tag>} holds: of the resources sharing a tag, the one of that kind names the
# link (a Lightning Evoker's skill and its Lightning Evocation share HS_MAGE_LIGHTNING_EVOKER: the property's name is
# "Lightning Evocation", as the game shows it)
GROUP_KINDS = {
    'PROPERTIES': ('TBaseProperty', 'TUnitAbilityModifier'), 'UNITS': ('TBaseUnitR',),
    'EQUIPMENT': ('TBaseEquipmentResource',), 'EQUIPMENT_UPGRADES': ('TEquipmentUpgradeR',),
    'SKILLS': ('TBaseHeroSkill',), 'SPECIAL_OPERATIONS': ('TSpecialOperationR',), 'STRUCTURES': ('TStructureR',),
    'STRUCTURE_UPGRADES': ('TStructureUpgradeR',), 'DEFENSES': ('TUnitDefenseMode',), 'PICKUPS': ('TPickupR',),
    'SIEGE_PROJECTS': ('TSiegeProjectR',), 'TOKENDEFINITION': ('TTokenDefinition',), 'TOKENSETBONUS': ('TTokenSetBonus',),
}


def plain_name(s):
    """a name without the game's grammar marks ("Arcanium Ore^ns")"""
    return re.sub(r'\^\w*', '', s).strip()


class Texts:
    def __init__(self, game, texts):
        self.game, self.T = game, texts
        learn_counted(texts)
        self.stats = collections.Counter()
        self.unresolved = collections.Counter()
        # True: a stored value only from the resources the text's own reach (see stored)
        self.reach_only = False
        print('indexing the game\'s resources...', flush=True)
        # which resources hold a text id or a tag: a decode is slow, a byte search is not
        want = {m.encode() for m, s in texts.items() if needs_resource(s)}
        want |= {t.encode() for s in texts.values() for t in re.findall(r'\{(?:GLOBAL\.[A-Z_]+\.)?([A-Za-z0-9_]+)(?:>|\.Hyperlink\}|\.Name\}|\})', s)}
        # and the data store paths a text link types in ({hex} = "{CHAOS_PULSE_CIRCLE_TARGETER>AREA>Radius}")
        want |= {t for raw in game.raw.values() for t in re.findall(rb'\{([A-Za-z0-9_]+)>', raw)}
        # and the GLOBAL names one types in ({combatproperty} = "{GLOBAL.PROPERTIES.VORTEX_STORM.Hyperlink}", the
        # Tempestuous Vortex's): their tag is in no text of the game. build_grouped makes their tooltips, as a page can
        # show a text with any resource's values (the three Leviathan landmarks share one, each with its enchantment)
        self.typed_globals = {'GLOBAL.%s.%s' % (g.decode(), t.decode()) for raw in game.raw.values()
                              for g, t in re.findall(rb'\{GLOBAL\.([A-Z_]+)\.([A-Za-z0-9_]+)(?:\.Hyperlink|\.Name)?\}', raw)}
        want |= {k.rsplit('.', 1)[1].encode() for k in self.typed_globals}
        # and the tags of the site's own links, which no text of the game names (OUTPOST_EXTRACTION_CAMP)
        want |= {key.rsplit('.', 1)[1].encode() for links in SITE_LINKS.values() for key in links.values()}
        # and the few tags that are no plain word (NAMED), each looked for on its own
        odd = {t.encode() for s in texts.values() for t in re.findall(r'\{GLOBAL\.[A-Z_]+\.(%s)' % NAMED, s) + re.findall(r'\{(%s)>' % NAMED, s)
               if not re.fullmatch(r'[A-Za-z0-9_]+', t)}
        self.where = collections.defaultdict(list)
        for rid, raw in game.raw.items():
            for tok in set(TOKEN.findall(raw)) & want: self.where[tok.decode()].append(rid)
            for tag in odd:
                if tag in raw: self.where[tag.decode()].append(rid)
        self.globals = self._libraries()
        self._users, self._tagged, self._done, self._concepts, self._linked, self._shown_by = {}, {}, {}, {}, {}, {}
        self._defaults, self._elsewhere = {}, {}
        self.unused = set()    # texts with values to type in that no resource shows
        self.guessed = set()   # texts with a value taken of several that differ, nothing telling which (stored)
        self.typed_differ = set()
        self._guess = False

    # ---- what the GLOBAL names stand for ----
    def _libraries(self):
        out = {}
        for rid in self.game.of_class('TEDataStoreResource'):
            count = fields(fields(self.game.node(rid)).get('Data Store')).get('Count')
            for item in (count[1] if count and count[0] == 'l' else []):
                parts = item[1] if item[0] == 'l' else []
                if len(parts) < 2: continue
                key, v = value(parts[0]), parts[1]
                if not key or key in out or v[0] != 'o': continue
                if v[1] == 'TEDataStoreValueResource':
                    r = refs(fields(v).get('Resource'))
                    if r and r[0][1] in self.game.raw: out[key] = ('res', r[0][1])
                elif v[1] in ('TEDataStoreValueInt', 'TEDataStoreValueFloat', 'TEDataStoreValueString'):
                    vals = [value(n) for l, o, n in v[2] if n and n[0] == 'v']
                    out[key] = ('val', vals[0] if vals else ('' if 'String' in v[1] else '0'))
        return out

    def tagged_all(self, tag):
        """the resources whose DataStoreTag is tag, or that hold an object with it (Chaos Pulse's targeter is written
        inside the ability): several can share one (three hold STUNNED_EFFECT_DESCRIPTION)"""
        if tag not in self._tagged:
            self._tagged[tag] = [r for r in self.where.get(tag, []) if self.tag_node(r, tag)]
        return self._tagged[tag]

    def tag_node(self, rid, tag):
        """the resource if its DataStoreTag is tag, else the first object in it whose DataStoreTag is"""
        def find(n):
            if not n: return None
            if n[0] == 'o':
                if value(fields(n).get('DataStoreTag')) == tag: return n
                for l, o, v in n[2]:
                    got = find(v)
                    if got: return got
            elif n[0] == 'l':
                for x in n[1]:
                    got = find(x)
                    if got: return got
            return None
        return find(self.game.node(rid))

    def tagged(self, tag, context=()):
        """the resource with DataStoreTag tag the game would take: the only one, else the only one the text's own
        resources link to (or the resources they link to)"""
        found = self.tagged_all(tag)
        if len(found) <= 1: return found[0] if found else None
        own = [r for r in found if r in context]
        if len(own) == 1: return own[0]
        # the nearest: Chaos Pulse reaches its Insanity through its plugin, randomizer and effect
        for depth in range(2, NEAREST_DEPTH + 1):
            near = [r for r in found if r in self.linked(context, depth)]
            if near:
                # found by the links, not as the text's own: the nearest can be a Single Shot version, one link
                # nearer than the repeating one the game shows (the Cryomancer Ascension's 90 for 30)
                self._guess = True
                return near[0] if len(near) == 1 else None
        return None

    def nearest(self, tag, context=()):
        """the resources with DataStoreTag tag nearest the text's own (as tagged), however many: [] if none links"""
        found = self.tagged_all(tag)
        if not context: return []
        own = [r for r in found if r in context]
        if own: return own
        for depth in range(2, NEAREST_DEPTH + 1):
            near = [r for r in found if r in self.linked(context, depth)]
            if near: return near
        return []

    def linked(self, rids, depth=2):
        """the resources these link to, and the ones those link to, depth links on"""
        key = (tuple(sorted(rids)), depth)
        if key not in self._linked:
            out, step = set(rids), set(rids)
            for _ in range(depth):
                nxt = set()
                for r in step:
                    if r in self.game.raw: nxt |= {i for n, i in all_refs(self.game.node(r))}
                step = nxt - out
                out |= nxt
            self._linked[key] = out
        return self._linked[key]

    def link_text(self, rid, *names, own=True):
        """the text of the first of a resource's text links named in names, filled in with its own values; own: the
        resource is the text's context (of the effects sharing a tag, the one it links to)"""
        f = fields(self.game.node(rid))
        for n in names:
            link = f.get(n)
            mid = msgid(link) if link else None
            if mid and mid in self.T:
                found = tooltips.links(link)
                # a key typed in with no value ("{GLOBAL.UnitConcept.Hyperlink}" = "") is filled as usual
                vals = {k: v for k, v in found[0][2] if v not in (None, '')} if found else {}
                return self.fill(self.T[mid], vals, mid, (rid,) if own else ())
        return None

    def concept(self, key, part):
        """{GLOBAL.<key>} (part None), {GLOBAL.<key>.Hyperlink} or {GLOBAL.<key>.Name}"""
        k = (key, part)
        if k not in self._concepts:
            self._concepts[k] = '[hyperlink,GLOBAL.%s]{GLOBAL.%s}[/hyperlink]' % (key, key)    # while it is worked out
            self._concepts[k] = self._concept(key, part)
        return self._concepts[k]

    def _concept(self, key, part):
        g = self.globals.get(key)
        if not g:
            self.unresolved['GLOBAL.' + key] += 1
            return '[hyperlink,GLOBAL.%s]{GLOBAL.%s}[/hyperlink]' % (key, key)    # the site names it
        if g[0] == 'val': return g[1]
        rid = g[1]
        if part == 'Name':
            t = self.link_text(rid, 'Title String', 'Screen Name', 'Name String')
            return plain_name(t) if t is not None else key
        t = self.link_text(rid, 'Hyperlink')
        if t: return t
        name = self.link_text(rid, 'Title String', 'Screen Name', 'Name String')
        return '[hyperlink,GLOBAL.%s]%s[/hyperlink]' % (key, plain_name(name) if name else '{GLOBAL.%s}' % key)

    def in_group(self, group, tag):
        """the resources with DataStoreTag tag a {GLOBAL.<group>.<tag>} link names, the one the game takes first: of
        the library's kind (GROUP_KINDS), the lowest id. Athletics, a form trait, and Very Fast Movement share
        VERY_FAST_MOVEMENT: the game names it Very Fast Movement, 000003E3 before 0000048B, as the dump does 27 of the 29
        properties sharing a tag (Lightning Evocation goes by the kind; of Summon Animal it doesn't tell)"""
        found = self.tagged_all(tag)
        kinds = GROUP_KINDS.get(group, ())
        S = self.game.S
        fits = lambda r: any(S.isa(aow4diff.res_head(self.game.raw[r])[0], k) for k in kinds)
        return sorted(found, key=lambda r: (not fits(r), r))

    def grouped(self, group, tag, part):
        """{GLOBAL.PROPERTIES.<tag>} and the like: the resource with that DataStoreTag, by its Screen Name (a pickup's is
        ScreenName: Mating Season's "Water egg pickup guarded" is an Egg)"""
        # named after the one the game takes (in_group): its own values only when it is the only one ("2 Extra
        # Retaliations" and "Extra Retaliation" share EXTRA_RETALIATION)
        found = self.in_group(group, tag)
        name = next((n for n in (self.link_text(r, *NAME_FIELDS, own=len(found) == 1) for r in found)
                     if n is not None), None)
        if name is None:
            self.unresolved['GLOBAL.%s.%s' % (group, tag)] += 1
            name = tag.replace('_', ' ').capitalize()
        keep = NO_PLURAL if re.search(r'\^\w*[ps]\b', name) else ''    # "Arcanium Ore^ns" stays singular
        name = plain_name(name)
        return name if part == 'Name' else '[hyperlink,GLOBAL.%s.%s]%s%s[/hyperlink]' % (group, tag, name, keep)

    def defaults(self, cls):
        """{field label without spaces, lower case: value} of a class's whole-number fields, as the game reads the
        ones a resource leaves out (the serializer skips defaults: Pacified's Num Turns, 1)"""
        if cls not in self._defaults:
            S, out = self.game.S, {}
            cid = S.by_name.get(cls)
            for c in S.chain(cid) if cid else ():
                for f in S.cls[c]['f'].values():
                    d = S.display(c, f[2]) if f[2] is not None else None
                    if d and f[1] in decode.INT_SLOTS:
                        out.setdefault(d[0].replace(' ', '').lower(), self.game.D.default_text(f, 4))
            out.update(FLOAT_DEFAULTS.get(cls, {}))
            self._defaults[cls] = out
        return self._defaults[cls]

    def stored(self, key, context=()):
        """{TAG>Field} or {TAG>AREA>Radius}: the field of the resource with that DataStoreTag, when it holds one
        clear number. Of several resources sharing the tag, the text's own; when nothing tells which they are versions
        of one effect, and it shows the lowest, as the game does until one applies to a unit (a Single Shot attack's
        enhanced form uses a higher one). With reach_only, none when no resource with the tag is the text's own or one
        they link to, as the game shows it: Paragon of Materium's text is the Materium Dedication's, "+{HS_DEDICATION_
        MATERIUM_MOD>BONUS>DEFENSE>Armor} Defense", whose property the skill does not link: the game's "+ Defense"."""
        tag = key.strip('{}').split('>')[0]
        if self.reach_only and context and not self.nearest(tag, context): return ''
        rid = self.tagged(tag, context)
        v = self.stored_in(rid, key) if rid else None
        if v is not None: return v
        # of those the text's own resources link to, when it has some (Ice Focus' text: its two Chilled checks, 60
        # and 90, of the five CHILLED_RESISTANCE has: 60, as the game's own text says; was 30, the lowest of all)
        vals = {self.stored_in(r, key) for r in self.nearest(tag, context)} - {None}
        if not vals: vals = {self.stored_in(r, key) for r in self.tagged_all(tag)} - {None}
        # not a zero or a -1, "forever" (a summon's Turns To Live, a dispel's Num Things To Dispel)
        if len(vals) > 1: vals = {v for v in vals if int(v) > 0} or vals
        if len(vals) > 1: self._guess = True
        return min(vals, key=lambda v: abs(int(v))) if vals else None

    def stored_in(self, rid, key):
        path = key.strip('{}')
        parts = path.split('>')
        hints, field = [p.lower() for p in parts[1:-1]], parts[-1].replace(' ', '').lower()
        cut = len(path) >= KEY_LIMIT
        node = self.tag_node(rid, parts[0])
        linked = STORED_IN_LINK.get(field)
        if linked:
            r = refs(fields(node).get(linked))
            if not r or r[0][1] not in self.game.raw: return None
            node = self.game.node(r[0][1])
        name = next((k for k in [*STORED_AS, *STORED_PER_INCOME] if k.startswith(field)), field) if cut else field
        if name in STORED_PER_INCOME:
            block, show = STORED_PER_INCOME[name]
            return self.field_value(fields(node).get(block), [], 'value', show, nonzero=True)
        labels, show = STORED_AS.get(name, ('', None))
        for label in filter(None, labels.split('|')):
            v = self.field_value(node, hints, label, show)
            if v is not None: return v
        if field.startswith('resolved'):    # any other percentage: ResolvedProcChance, Proc Chance
            return self.field_value(node, hints, field[len('resolved'):], percent, cut)
        return self.field_value(node, hints, field, whole, cut)

    def field_value(self, node, hints, field, show=whole, cut=False, nonzero=False):
        """the field's one number as the game shows it, none if it holds several or a fraction. cut: field is the
        start of a name the game's key limit cut off; nonzero: leave out the zeros"""
        found = []
        def named(label): return label.startswith(field) if cut else label == field
        def walk(n, path):
            if not n: return
            if n[0] == 'o':
                have = False
                for (l, o, v) in n[2]:
                    p = path + '/' + l.lower()
                    if named(l.replace(' ', '').lower()):
                        have = True
                        if v and v[0] == 'v': found.append((p, value(v)))
                    # a circle area with nothing stored reads as an empty tag set: radius 1
                    if field == 'addedradius' and l == 'Area' and v == ('t', ()): found.append((p, '1'))
                    walk(v, p)
                if not have:
                    d = next((x for k, x in self.defaults(n[1]).items() if named(k)), None)
                    # a circle area, a class the schema does not name: its first field is the radius, 1 if left out
                    if d is None and n[1] is None and field == 'addedradius' and path.endswith('/area'):
                        d = value(dict((l, v) for l, o, v in n[2]).get('field_1')) or '1'
                    if d is not None: found.append((path + '/' + field, d))
            elif n[0] == 'l':
                for x in n[1]: walk(x, path)
        walk(node, '')
        for h in hints:
            narrowed = [f for f in found if h in f[0]]
            if narrowed: found = narrowed
        vals = {v for p, v in found if not (nonzero and float(v) == 0)}
        if len(vals) != 1 or not re.fullmatch(r'-?\d+(\.\d+)?', next(iter(vals))): return None
        shown = show(decimal.Decimal(vals.pop())).normalize()
        return format(shown, 'f') if shown == shown.to_integral() else None

    # ---- texts ----
    def users(self, mid):
        """the values typed into the text links that show mid, those most of them have. A key those leave out that
        another link types in is kept apart (_elsewhere), for fill to take when nothing else gives its value"""
        if mid not in self._users:
            seen, shown_by, typed = collections.Counter(), [], collections.defaultdict(collections.Counter)
            for rid in self.where.get(mid, []):
                for path, m, kv in tooltips.links(self.game.node(rid)):
                    if m == mid:
                        vals = tuple(sorted((k, v) for k, v in kv if v not in (None, '')))
                        seen[vals] += 1
                        for k, v in vals: typed[k][v] += 1
                        shown_by.append(rid)
            self._shown_by[mid] = shown_by
            if len(seen) > 1:
                self.stats['texts whose resources differ'] += 1
                self.typed_differ.add(mid)    # the most common of what they type in: a guess (Pandemonium's 90)
            if not seen: self.unused.add(mid)
            self._users[mid] = dict(seen.most_common(1)[0][0]) if seen else {}
            self._elsewhere[mid] = {k: c.most_common(1)[0][0] for k, c in typed.items() if k not in self._users[mid]}
        return self._users[mid]

    def fill(self, s, vals, mid='', context=()):
        def one(m):
            key = m.group(0)
            if key in vals: return vals[key]
            g = re.fullmatch(r'\{GLOBAL\.([A-Z_]+)\.(%s)(?:\.(Hyperlink|Name)\.?)?\}' % NAMED, key)
            if g and g.group(1).isupper() and not g.group(1).endswith('Concept'):
                return self.grouped(g.group(1), g.group(2), g.group(3))
            g = re.fullmatch(r'\{GLOBAL\.(%s)(?:\.(Hyperlink|Name)\.?)?\}' % NAMED, key)
            if g: return self.concept(g.group(1), g.group(2))
            g = re.fullmatch(r'\{LOC\.([^{}]+)\}', key)
            if g:
                t = self.T.get(g.group(1))
                if t is not None: return t
            if '>' in key:
                v = self.stored(key, context)
                if v is not None: self.stats['stored values filled'] += 1; return v
            # typed in by another resource showing the text: the Evolved spell Consecrating Firestorm types in its
            # "{CONSECRATING_FIRESTORM_SPELL>Duration}" (3), a field the spell lacks; its tome skill, showing the
            # same text, types in nothing. Of the two, the first is taken: the skill's
            v = self._elsewhere.get(mid, {}).get(key)
            if v is not None: self.stats['values typed in by another resource'] += 1; return v
            # a script's text variables: "{Player.Name}" and "{INT_Previous}" read as Player and Previous
            g = re.fullmatch(r'\{(\w+)\.Name\}|\{INT_(\w+)\}', key)
            if g: return spaced(g.group(1) or g.group(2))
            self.stats['values left for play'] += 1
            return '\0' + key.strip('{}') + '\1'    # left as is; the next round must not fill it again
        for _ in range(4):
            filled = KEY.sub(one, s)
            if filled == s: break
            s = filled
        return s

    def __call__(self, mid):
        if mid not in self._done:
            s = self.T[mid]
            vals = self.users(mid) if needs_resource(s) else {}
            self._guess = False
            s = self.fill(s, vals, mid, self._shown_by.get(mid, ()))
            if self._guess or mid in self.typed_differ: self.guessed.add(mid)
            s = site_markup(s).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')
            self._done[mid] = s
        return self._done[mid]


# a text's words and its numbers, markup and links aside: how a text of all.json is matched to the dump's rendering
MARKUP = re.compile(r'\[hyperlink,[^\]]*\]|\[/hyperlink\]|<[^>]*>|\[[^\]]*\]')


def words_and_numbers(s):
    rest = MARKUP.sub(' ', s or '')
    return ' '.join(re.findall(r'[A-Za-z]+', rest)).lower(), tuple(re.findall(r'\d+', rest))


def renumber(s, numbers):
    """s with the numbers outside its markup, in order, replaced by these"""
    it = iter(numbers)
    parts = re.split('(%s)' % MARKUP.pattern, s)
    return ''.join(p if i % 2 else re.sub(r'\d+', lambda m: next(it), p) for i, p in enumerate(parts))


def dump_renderings(site):
    """the numbers the game's own texts in the dump (Data/EN, the DUMPALL files) show, by their words"""
    out = collections.defaultdict(set)
    def walk(x):
        if isinstance(x, str):
            if len(x) > 25 and re.search(r'\d', x):
                w, n = words_and_numbers(x)
                out[w].add(n)
        elif isinstance(x, list):
            for i in x: walk(i)
        elif isinstance(x, dict):
            for v in x.values(): walk(v)
    for f in sorted(os.listdir(os.path.join(site, 'Data', 'EN'))):
        if f.endswith('.json') and f not in ('all.json', 'concept_tooltips.json'):
            walk(json.load(open(os.path.join(site, 'Data', 'EN', f), encoding='utf-8-sig')))
    return out


def as_rendered(texts_of, mid, text, dump):
    """a text with a value guessed (stored: several resources share its tag, nothing telling which) takes the
    numbers the game's own rendering of it in the dump has: the one, else the lowest of those, as the game shows a
    shared text until one applies (2026-11-24: 23 such texts read 30% where the game's read 60% or 90%, a spell's
    Chilled check being further from its text than alltexts looks; the shared status texts read 30% no ability has).
    A value typed in or of one resource is the live game's and stays (the dump can be older than the mod)"""
    if mid not in texts_of.guessed: return text
    w, n = words_and_numbers(text)
    shown = dump.get(w)
    if not shown or n in shown or not n: return text
    target = min(shown, key=lambda t: tuple(int(x) for x in t))
    if len(target) != len(n): return text
    texts_of.stats["guessed values taken from the game's own rendering in the dump"] += 1
    return renumber(text, target)


def build(texts_of, old, dump=None):
    """all.json's entries with every text the game has written anew, in all.json's own order (upstream's, which is
    no plain sort), new ids after them"""
    entries = {e['id']: dict(e) for e in old}
    order = [e['id'] for e in old]
    changed, added, same, kept = 0, 0, 0, 0
    for mid in sorted(texts_of.T):
        if '@' not in mid or mid.startswith('@'): continue
        id_, field = mid.rsplit('@', 1)
        field = field.lower()
        if field in ('id', 'dlc'): continue
        new = site_links(id_, as_rendered(texts_of, mid, texts_of(mid), dump or {}))
        if id_ not in entries: order.append(id_)
        e = entries.setdefault(id_, {'id': id_})
        # a text no resource shows has no values to fill in: the one the site has keeps its numbers
        if mid in texts_of.unused and TYPED.search(texts_of.T[mid]) and field in e:
            # its wording stays; its lists and plural forms are written as the site's other texts
            text = re.sub(r'\[hyperlink\.(\w+)(?:\.\w+)*\]', r'[hyperlink,GLOBAL.\1]', e[field])
            text = re.sub(r'<<([^<>:]*)>>', r'\1', many(text))
            e[field] = site_links(id_, agree(style_tags(rebuild_lists(text))))
            kept += 1
            continue
        if id_.startswith('DLC@') and 'DLC' not in e: e['DLC'] = id_.split('@')[1]
        if field not in e: added += 1
        elif e[field] != new: changed += 1
        else: same += 1
        e[field] = new
    return [entries[k] for k in order], {'unchanged': same, 'changed': changed, 'added': added,
                                         'kept (no resource shows them)': kept}


def build_concepts(texts_of, old):
    """concept_tooltips.json: {"GLOBAL.<key>": {name, icon, globalName, displayHtml, description}} for every concept
    the game's tooltip libraries name. name is the Title's text, icon its icon, displayHtml the wording inside the
    concept's Hyperlink ("<hp></hp> Hit Point"), description its Description String with its links (the site opens a
    tooltip on top of the tooltip, as the game does). Concepts the game no longer has stay as they are."""
    out = dict(old)
    made = 0
    for key, (kind, rid) in sorted(texts_of.globals.items()):
        if kind != 'res' or texts_of.game.cls(rid) != CONCEPT: continue
        f = fields(texts_of.game.node(rid))
        mid = lambda n: msgid(f.get(n)) if f.get(n) else None
        title_mid, desc_mid, link_mid = mid('Title String'), mid('Description String'), mid('Hyperlink')
        if not title_mid or title_mid not in texts_of.T: continue
        title = texts_of(title_mid)
        name = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>|\[/?hyperlink[^\]]*\]|\[[\w-]+/\]', '', title)).strip()
        if not name: continue
        link = texts_of(link_mid) if link_mid and link_mid in texts_of.T else ''
        # the icon: the Title's, else the Hyperlink's, else the one the site had ("personalityAstral02")
        icon = re.search(r'<([\w-]+)></\1>', title) or re.search(r'<([\w-]+)></\1>', link)
        icon = icon.group(1) if icon else (old.get('GLOBAL.' + key) or {}).get('icon')
        display = name
        inner = re.search(r'\[hyperlink,[^\]]*\](.*?)\[/hyperlink\]', link)
        if inner and inner.group(1).strip(): display = inner.group(1).strip()
        description = texts_of(desc_mid) if desc_mid and desc_mid in texts_of.T else ''
        out['GLOBAL.' + key] = {'name': name, 'icon': icon or None, 'globalName': 'GLOBAL.' + key,
                                'displayHtml': display, 'description': description}
        made += 1
    return out, made


DESCRIPTION_FIELDS = ('Screen Description', 'Description', 'Description String', 'Tooltip Description', 'Lore')
# the icon a resource's tooltip shows, of the icons it links to (not a banner's, an orbit's or a resource overlay's)
ICON_FIELDS = ('Large Icon Link', 'Icon Link', 'Icon', 'TML Icon Link', 'Shield Icon Link')


def build_grouped(texts_of, texts, out, site, libraries, write_icons=True):
    """concept tooltips for the links to a property, unit, equipment... ([hyperlink,GLOBAL.PROPERTIES.BURNING]): the
    resource with that DataStoreTag, its Screen Name, description and icon: "image", the icon resource's id, exported
    to Icons/UnitIcons/<id>.png as abilities.py exports an ability's (Seal of Transference's red seal). Left out where
    the site already shows the ability of that name (Data/EN/Abilities.json, Data/GEN/ExtraToolTips.json, and
    LinkedAbilities.json, which abilities.py writes before), whose tooltip has its icon."""
    import abilities as linked_abilities, clbicons  # abilities.py imports this file
    abilities = set()
    for path in (os.path.join(site, 'Data', 'EN', 'Abilities.json'), os.path.join(site, 'Data', 'GEN', 'ExtraToolTips.json'),
                 os.path.join(site, 'Data', 'GEN', 'LinkedAbilities.json')):
        if os.path.exists(path):
            for a in json.load(open(path, encoding='utf-8-sig')):
                if isinstance(a, dict) and a.get('name'): abilities.add(a['name'].split('^')[0].strip().lower())
    linked = set()
    for e in texts:
        for v in e.values():
            if isinstance(v, str): linked.update(re.findall(r'\[hyperlink,(GLOBAL\.[A-Z_]+\.%s)\]' % NAMED, v))
    linked |= texts_of.typed_globals    # Eldritch Wake: only Landmarks.json's Leviathan Tail links it
    made, icons = 0, 0
    for key in sorted(linked):
        group, tag = key.split('.')[1:]
        tagged = texts_of.in_group(group, tag)
        rid = next(iter(tagged), None)
        if not rid: continue
        name = texts_of.link_text(rid, 'Screen Name', 'Name', 'Title String', 'ScreenName')
        if not name: continue
        description = texts_of.link_text(rid, *DESCRIPTION_FIELDS) or ''
        # a text that links to itself says nothing: the Curse of the Damned spell's "Target province gains [hyperlink,
        # ...CURSE_OF_THE_DAMNED]". Then another resource with the tag that does say what it is, its province property
        # ("Units in this province: ..."). Kept when there is none (Song of the Winds, as in the game)
        self_link = '[hyperlink,%s]' % key
        if self_link in description:
            for other in tagged[1:]:
                text = texts_of.link_text(other, *DESCRIPTION_FIELDS) or ''
                other_name = texts_of.link_text(other, 'Screen Name', 'Name', 'Title String', 'ScreenName')
                if other_name and text.strip() and self_link not in text:
                    rid, name, description = other, other_name, text
                    break
        # without the icon of its kind: "[conduit/] Altar of Marching Gloom" is the Altar of Marching Gloom
        # its counted word as the game counts it: "+1 <<m:Retaliation Attack>>" is +1 Retaliation Attack
        name = plain_name(re.sub(r'<[^>]+>|\[/?hyperlink[^\]]*\]|\[[\w-]+/\]', '', many(name)))
        if not name or name.lower() in abilities: continue
        description = site_markup(description).replace('\0', '<eventColor>{').replace('\1', '}</eventColor>')
        if not description.strip(): continue
        out[key] = {'name': name, 'icon': None, 'globalName': key, 'displayHtml': name, 'description': description}
        made += 1
        # the first icon the game's libraries hold as an image (a unit's icon is drawn from its model: none)
        f = fields(texts_of.game.node(rid))
        for n in ICON_FIELDS:
            link = refs(f.get(n))
            icon = link[0][1] if link else None
            found = linked_abilities.icon_image(texts_of.game.raw[icon], libraries) if icon in texts_of.game.raw else None
            if not found or found[1]['format'] != clbicons.RGBA: continue
            png = os.path.join(site, 'Icons', 'UnitIcons', '%s.png' % icon)
            if write_icons and not os.path.exists(png):
                clbicons.write_png(png, found[1]['width'], found[1]['height'], found[0].pixels(found[1]))
                icons += 1
            out[key]['image'] = icon
            break
    return made, icons


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--acp', help='the mod (default: as released, the copy in the Steam Workshop folder)')
    ap.add_argument('--no-mod', action='store_true', help='read the game alone')
    ap.add_argument('--dry-run', action='store_true', help='report what would change, write nothing')
    args = ap.parse_args()
    cfg = aow4diff.load_config()
    site = args.site or cfg.get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    acp = None if args.no_mod else args.acp or aow4diff.live_mod(cfg)
    game = Game(cfg, acp)
    texts = Texts(game, tooltips.load_texts(cfg['game'], os.path.dirname(acp) if acp else ''))
    path = os.path.join(site, 'Data', 'EN', 'all.json')
    old = json.load(open(path, encoding='utf-8-sig'))
    # ALLTEXTS_NO_DUMP=1: without the dump's numbers, to see how the rules alone do
    new, counts = build(texts, old, {} if os.environ.get('ALLTEXTS_NO_DUMP') else dump_renderings(site))
    print('%d entries: %s' % (len(new), ', '.join('%d %s' % (n, k) for k, n in counts.items())))
    for k, n in texts.stats.items(): print('  %d %s' % (n, k))
    if texts.unresolved:
        print('  %d GLOBAL names the game\'s libraries lack, the most used:' % len(texts.unresolved),
              ', '.join('%s (%d)' % kv for kv in texts.unresolved.most_common(8)))
    cpath = os.path.join(site, 'Data', 'EN', 'concept_tooltips.json')
    old_concepts = json.load(open(cpath, encoding='utf-8-sig')) if os.path.exists(cpath) else {}
    concepts, made = build_concepts(texts, {k: v for k, v in old_concepts.items() if k.count('.') == 1})
    import abilities  # it imports this file
    grouped, icons = build_grouped(texts, new, concepts, site, abilities.icon_images(cfg), not args.dry_run)
    print('%d concepts: %d from the game, %d the game no longer has kept, %d links to properties, units and the like'
          ' (%d with an icon, %d icons exported)'
          % (len(concepts), made, len(concepts) - made - grouped, grouped,
             sum('image' in c for c in concepts.values()), icons))
    if args.dry_run: return new, concepts
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(new, f, indent=2, ensure_ascii=False)
    print('->', path)
    with open(cpath, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(concepts, f, indent=2, ensure_ascii=False)
    print('->', cpath)


if __name__ == '__main__':
    main()
