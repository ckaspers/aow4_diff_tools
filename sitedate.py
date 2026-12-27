"""Sets the "Updated:" date at the top of the website (HTML/header.html) to today: a step of update_site.bat.

  python sitedate.py [--site PATH]"""
import argparse, datetime, os, re, sys

def written(d):
    """December 1st, 2026"""
    end = 'th' if 10 < d.day < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')
    return f'{d:%B} {d.day}{end}, {d.year}'

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--site', help='the website\'s folder (default: "site" in config.json)'); args = ap.parse_args()
    if not args.site:
        import aow4diff
        args.site = aow4diff.load_config().get('site') or sys.exit('Give the website\'s folder with --site, or set "site" in config.json')
    path = os.path.join(args.site, 'HTML', 'header.html')
    text = open(path, encoding='utf-8', newline='').read()
    new, n = re.subn(r'(<span class="hud-date">Updated: )[^<]*', lambda m: m[1] + written(datetime.date.today()), text)
    if n != 1: sys.exit(f'{path}: the "Updated:" date is there {n} times, not once, so it is left as it was')
    if new != text: open(path, 'w', encoding='utf-8', newline='').write(new)
    print('Updated:', written(datetime.date.today()))
