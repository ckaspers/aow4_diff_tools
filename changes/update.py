"""The website's page of what the mod changes (HTML/Changes.html), made anew from the game: update_site.bat's last step.

  python changes/update.py [--vanilla "<folder of a DUMPALL without the mod>"] [--acp mod.acp] [--page-only]

It compares the site's own dump (Data/EN, with the mod) with one made with the mod switched off. The game writes a dump to
%APPDATA%/Paradox Interactive/Age of Wonders 4/JSONDump; one without the mod is kept there in a folder whose name begins with Vanilla,
and the newest of these is used. A game update needs a new one: with an older dump, what the update changed would show as the mod's.
What the dumps lack comes from the game's files and the mod's as players have it, Steam's Workshop copy; --acp reads another, to see edits not released yet.
--page-only skips game_extras.py, which reads the rest from the game's files and the mod's (over a minute): for changes to the page itself."""
import argparse, glob, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); sys.path[:0] = [TOOLS, HERE]
import aow4diff, empiretree

ap = argparse.ArgumentParser(); ap.add_argument('--vanilla'); ap.add_argument('--acp'); ap.add_argument('--page-only', action='store_true'); args = ap.parse_args()
cfg, made = aow4diff.load_config(), lambda d: os.path.getmtime(d + '/Units.json')
dumps = os.path.expandvars('%APPDATA%/Paradox Interactive/Age of Wonders 4/JSONDump')
found = [args.vanilla] if args.vanilla else sorted((os.path.dirname(f) for f in glob.glob(dumps + '/Vanilla*/Units.json')), key=made)
if not found: sys.exit(f'The changes page needs a dump without the mod: switch the mod off, run DUMPALL and move the new files into a folder "Vanilla <date>" in {dumps}')
vanilla = os.path.normpath(found[-1])
print('without the mod:', vanilla, flush=True)
if not args.vanilla and made(vanilla) < os.path.getmtime(cfg['game'] + '/AOW4.exe'):
    sys.exit('The game was updated after that dump, so the changes page is left as it was. Make a new dump without the mod (switch the mod off, run DUMPALL,\n'
             f'move the files into a folder "Vanilla <date>" in {dumps}), then run this again.')
live = args.acp or empiretree.live_mod(cfg)
if made(cfg['site'] + '/Data/EN') > os.path.getmtime(live):
    print('Note: the website\'s dump is newer than the released mod in Steam\'s Workshop folder. The page takes some values from each, so edits that aren\'t\n'
          'released yet show in part. Once the release is out and Steam has downloaded it, run "python changes/update.py" again.', flush=True)
for step in ([] if args.page_only else [['game_extras.py', vanilla, *([os.path.abspath(args.acp)] if args.acp else [])]]) + [['build.py', '--vanilla', vanilla]]:
    done = subprocess.run([sys.executable, '-X', 'utf8', f'{HERE}/{step[0]}', *step[1:]])
    if done.returncode: sys.exit(done.returncode)
