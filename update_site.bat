@echo off
rem After a new DUMPALL dump is copied into the website: its texts, unit categories, city tree, magic materials, ancient wonders, world map sites, spells, artifacts, the tomes' units, the tomes' casting points, kinds, cultures, skill icons and Ascensions, Architect attacks, units' figures, upkeep and medals, the free cities' upgrade sets, the Archon Prophecy's Visions, what a faction is made of, the Empire Tree, the Pantheon's trees, the destiny traits' events, unit enchantments, hero skills' and items' sources, status effects and what of the abilities no player meets, from the
rem live game with the mod as released (Steam's Workshop copy: aow4diff.live_mod); and the share links' lookup lists, from the dump. In this order: alltexts.py leaves the abilities abilities.py writes out of the concept
rem tooltips.
cd /d "%~dp0"
set PY=python
where py >nul 2>nul && set PY=py -3
%PY% abilities.py || goto failed
%PY% alltexts.py || goto failed
%PY% spawnsets.py || goto failed
%PY% tmlicons.py || goto failed
%PY% realmtraits.py || goto failed
%PY% citytree.py || goto failed
%PY% magicmaterials.py || goto failed
%PY% ancientwonders.py || goto failed
%PY% worldmap.py || goto failed
%PY% spells.py || goto failed
%PY% artifacts.py || goto failed
%PY% tomeunits.py || goto failed
%PY% tomes.py || goto failed
%PY% affinityattacks.py || goto failed
%PY% unitextras.py || goto failed
%PY% freecities.py || goto failed
%PY% prophecies.py || goto failed
%PY% factions.py || goto failed
%PY% empiretree.py || goto failed
%PY% pantheon.py || goto failed
%PY% destinytraits.py || goto failed
%PY% enchantments.py || goto failed
%PY% heroskills.py || goto failed
%PY% heroitems.py || goto failed
%PY% statuseffects.py || goto failed
%PY% inplay.py || goto failed
%PY% builderlookup.py || goto failed
rem the date at the top of the site
%PY% sitedate.py || goto failed
rem last, as it can stop: the page of what the mod changes: it needs a second dump, made with the mod off (changes\update.py says how)
%PY% changes\update.py || goto failed
echo.
echo Done: look over the changes in the website's folder before committing them.
pause
exit /b 0
:failed
echo.
echo Stopped: the step above failed, the ones after it did not run.
pause
exit /b 1
