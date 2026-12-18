"""Build the Poki-ready (or itch.io) version of Street Heat 3D.

Reads street-heat-3d.html, bundles three.js locally (no CDN) and writes a
folder plus a zip with index.html at its root. Rerun it after the game changes.
  poki: adds the Poki SDK hooks (loading finished, gameplay start/stop, ad
        breaks between runs) -> poki/ and street-heat-poki.zip
  itch, newgrounds, gamejolt, kongregate: no SDK, no ads -> a folder named after the target and a matching zip
  crazy: CrazyGames SDK v3 (midgame ad between runs, gameplay start/stop,
        respects the site's mute setting) -> crazy/ and street-heat-crazy.zip

Usage: python build-poki.py <path to unpacked three@0.160.0 npm package> [poki|itch|crazy|newgrounds|gamejolt|kongregate]
"""
import os, re, shutil, sys, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
PKG = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'node_modules', 'three')
TARGET = sys.argv[2] if len(sys.argv) > 2 else 'poki'
assert TARGET in ('poki', 'itch', 'crazy', 'newgrounds', 'gamejolt', 'kongregate')
OUT = os.path.join(ROOT, TARGET)

src = open(os.path.join(ROOT, 'street-heat-3d.html'), encoding='utf-8').read()

def rep(a, b):
    global src
    assert src.count(a) == 1, ('patch target not found exactly once', a[:80])
    src = src.replace(a, b)

# 1) three.js from local files instead of unpkg
src, n = re.subn(r'"three":\s*"https://unpkg\.com/three@0\.160\.0/build/three\.module\.js"', '"three": "./lib/three.module.min.js"', src)
assert n == 1
src, n = re.subn(r'"three/addons/":\s*"https://unpkg\.com/three@0\.160\.0/examples/jsm/"', '"three/addons/": "./lib/addons/"', src)
assert n == 1
assert 'unpkg.com' not in src and 'http://' not in src

if TARGET == 'poki':
  # 2) Poki SDK in <head> (stubbed if it fails to load, e.g. ad blockers or local testing)
  rep('</head>', '''<script src="https://game-cdn.poki.com/scripts/v2/poki-sdk.js"></script>
<script>if(!window.PokiSDK){const ok=()=>Promise.resolve();window.PokiSDK={init:ok,gameLoadingFinished(){},gameplayStart(){},gameplayStop(){},commercialBreak:ok,rewardedBreak:()=>Promise.resolve(false)}}</script>
</head>''')

  # 3) ad break + gameplay events around each run
  rep("b.onclick=e=>{e.stopPropagation();initAudio();start(i)}", "b.onclick=e=>{e.stopPropagation();initAudio();pokiStart(i)}")
  rep("if(state==='menu'&&e.code>='Digit1'&&e.code<='Digit6')start(+e.code.slice(5));",
      "if(state==='menu'&&e.code>='Digit1'&&e.code<='Digit6')pokiStart(+e.code.slice(5));")
  rep("function showOver(){", "function showOver(){pokiStop();")
  rep("if(e.code==='KeyP'&&state==='play')paused=!paused;",
      "if(e.code==='KeyP'&&state==='play'){paused=!paused;paused?pokiStop():pokiGo()}")
  rep("window.__game={", """// ---- Poki SDK glue ----
let pokiPlaying=false,pokiBusy=false;
function pokiGo(){if(!pokiPlaying){pokiPlaying=true;PokiSDK.gameplayStart()}}
function pokiStop(){if(pokiPlaying){pokiPlaying=false;PokiSDK.gameplayStop()}}
function pokiStart(st){if(pokiBusy)return;pokiBusy=true;pokiStop();
  PokiSDK.commercialBreak(()=>{if(AC)AC.suspend()}).catch(()=>{}).then(()=>{if(AC)AC.resume();pokiBusy=false;start(st);pokiGo()})}
PokiSDK.init().catch(()=>{}).then(()=>PokiSDK.gameLoadingFinished());
window.__game={""")

if TARGET == 'crazy':
  # 2) CrazyGames SDK v3 in <head>; if it is missing or 'disabled' (not on CrazyGames) the game runs without it
  rep('</head>', '<script src="https://sdk.crazygames.com/crazygames-sdk-v3.js"></script>\n</head>')
  # 3) midgame ad between runs (not before the first one), gameplay events, mute setting
  rep("b.onclick=e=>{e.stopPropagation();initAudio();start(i)}", "b.onclick=e=>{e.stopPropagation();initAudio();cgStart(i)}")
  rep("if(state==='menu'&&e.code>='Digit1'&&e.code<='Digit6')start(+e.code.slice(5));",
      "if(state==='menu'&&e.code>='Digit1'&&e.code<='Digit6')cgStart(+e.code.slice(5));")
  rep("function showOver(){", "function showOver(){cgStop();")
  rep("if(e.code==='KeyP'&&state==='play')paused=!paused;",
      "if(e.code==='KeyP'&&state==='play'){paused=!paused;paused?cgStop():cgGo()}")
  rep("function initAudio(){if(AC)return;", "function initAudio(){if(AC)return;setTimeout(cgAudio,0);")
  rep("window.__game={", """// ---- CrazyGames SDK glue ----
let cg=null,cgPlaying=false,cgBusy=false,cgAd=false,cgMute=false,cgRuns=0;
function cgAudio(){if(AC)(cgMute||cgAd)?AC.suspend():AC.resume()}
function cgGo(){if(cg&&!cgPlaying){cgPlaying=true;try{cg.game.gameplayStart()}catch(e){}}}
function cgStop(){if(cg&&cgPlaying){cgPlaying=false;try{cg.game.gameplayStop()}catch(e){}}}
function cgStart(st){if(cgBusy)return;cgBusy=true;cgStop();
  const go=()=>{if(!cgBusy)return;cgBusy=false;cgAd=false;cgAudio();start(st);cgGo()};
  if(!cg||cgRuns++===0)return go();
  try{cg.ad.requestAd('midgame',{adStarted(){cgAd=true;cgAudio()},adFinished:go,adError:go})}catch(e){go()}}
(async()=>{try{const S=window.CrazyGames&&window.CrazyGames.SDK;if(!S)return;await S.init();if(S.environment==='disabled')return;cg=S;
  const upd=()=>{cgMute=!!(cg.game.settings&&cg.game.settings.muteAudio);cgAudio()};upd();cg.game.addSettingsChangeListener(upd)}catch(e){cg=null}})();
window.__game={""")

# 4) never crash if storage is blocked inside the iframe
rep("let best=JSON.parse(localStorage.sh3d_best||'{\"t\":0,\"mi\":0}');",
    "let best={t:0,mi:0};try{best=JSON.parse(localStorage.sh3d_best||'{\"t\":0,\"mi\":0}')}catch(e){}")
rep("localStorage.sh3d_best=JSON.stringify(best);", "try{localStorage.sh3d_best=JSON.stringify(best)}catch(e){}")

# write output + copy only the three.js files the game imports (plus their relative imports)
shutil.rmtree(OUT, ignore_errors=True)
os.makedirs(os.path.join(OUT, 'lib', 'addons'))
open(os.path.join(OUT, 'index.html'), 'w', encoding='utf-8').write(src)
shutil.copy(os.path.join(PKG, 'build', 'three.module.min.js'), os.path.join(OUT, 'lib'))
jsm = os.path.join(PKG, 'examples', 'jsm')
todo = re.findall(r"from\s*'three/addons/([^']+)'", src)
done = set()
while todo:
    rel = os.path.normpath(todo.pop())
    if rel in done:
        continue
    done.add(rel)
    dst = os.path.join(OUT, 'lib', 'addons', rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy(os.path.join(jsm, rel), dst)
    code = open(os.path.join(jsm, rel), encoding='utf-8').read()
    for dep in re.findall(r"from\s*'(\.{1,2}/[^']+)'", code):
        todo.append(os.path.normpath(os.path.join(os.path.dirname(rel), dep)))

zp = os.path.join(ROOT, f'street-heat-{TARGET}.zip')
with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
    for d, _, fs in os.walk(OUT):
        for f in fs:
            full = os.path.join(d, f)
            z.write(full, os.path.relpath(full, OUT).replace(os.sep, '/'))
size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(OUT) for f in fs)
print(f'built {TARGET}/ ({len(done)} addon files, {size/1024:.0f} KB) and {zp} ({os.path.getsize(zp)/1024:.0f} KB)')
