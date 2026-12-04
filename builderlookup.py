"""The lookup lists behind an aow4db-style website's share links, brought up to date with its dump: a Faction Creator
link holds each choice as its place in Data/GEN/BuilderLookup.json, a Hero Builder link each skill as its place in
Data/GEN/BuilderLookupHero.json, so a choice missing there makes no link.

    python builderlookup.py --site PATH [--dry-run]

Adds at the end of BuilderLookup.json the ids it lacks of Data/EN/Traits.json, Data/GEN/FactionCreation.json,
Data/EN/Tomes.json, Data/EN/HeroSkills.json and Data/EN/Destinies.json, in that order, and at the end of
BuilderLookupHero.json the resids it lacks of Data/EN/HeroSkills.json. Nothing already there moves or goes, so every
link made before keeps working; an entry the game has dropped keeps its place. A file with nothing to add is left as it
is. Reads the site's files only, not the game. (Upstream's Node scripts Data/ParseFactionCreatorData.js and
ParseHeroCreatorData.js did this by hand.)
"""
import argparse, json, os, sys

import aow4diff

# the lists and what they hold: (file, key, the site's files whose entries go in it)
LOOKUPS = [
    ('BuilderLookup.json', 'id', ['EN/Traits.json', 'GEN/FactionCreation.json', 'EN/Tomes.json', 'EN/HeroSkills.json',
                                  'EN/Destinies.json']),
    ('BuilderLookupHero.json', 'resid', ['EN/HeroSkills.json']),
]


def read(path):
    with open(path, encoding='utf-8-sig') as f:
        return json.load(f)


def update(site, name, key, sources, dry_run):
    path = os.path.join(site, 'Data', 'GEN', name)
    with open(path, encoding='utf-8-sig', newline='') as f:
        text = f.read()
    entries = json.loads(text)
    have = {e.get(key) for e in entries}
    added = []
    for source in sources:
        for e in read(os.path.join(site, 'Data', *source.split('/'))):
            v = e.get(key)
            if v is not None and v not in have:
                have.add(v)
                added.append(v)
    print('%s: %d entries, %d to add' % (name, len(entries), len(added)))
    for v in added: print('  + %s' % v)
    if not added or dry_run: return
    entries += [{key: v} for v in added]
    # as upstream's scripts wrote it (JSON.stringify with 2 spaces), keeping the file's own last line end
    out = json.dumps(entries, indent=2, ensure_ascii=False) + ('\n' if text.endswith('\n') else '')
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)')
    ap.add_argument('--dry-run', action='store_true', help='only list what would be added')
    args = ap.parse_args()
    site = args.site or aow4diff.load_config().get('site')
    if not site: sys.exit('which website? pass --site or set "site" in config.json')
    for name, key, sources in LOOKUPS:
        update(site, name, key, sources, args.dry_run)


if __name__ == '__main__':
    main()
