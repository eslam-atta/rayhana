#!/usr/bin/env python3
# ريحانة: يسجّل الأحاديث والأسئلة بصوت واحد (ar-DZ-AminaNeural) ويركّبها في التطبيق.
# كل مقطع بيتقاس على سرعة الكلام المتوسطة؛ أي مقطع ناقص (edge-tts بيقطع أحياناً) بيتولد من جديد.
import asyncio, json, os, statistics, subprocess, sys, time, urllib.request
import edge_tts

VOICE = 'ar-DZ-AminaNeural'
RATE = '-10%'
AF = ("silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:start_silence=0.05,"
      "areverse,silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:start_silence=0.05,"
      "areverse,adelay=40:all=1,apad=pad_dur=0.12")
RAW = '/tmp/vz-raw'
OUT = 'assets/audio/vz'
HAD_URL = 'https://eslam-atta.github.io/hifz/data/hadiths.json'
QUE_URL = 'https://eslam-atta.github.io/hifz/data/questions.json'
LOCAL = os.environ.get('VZ_SRC_DIR') or ''
WORKFLOW = '.github/workflows/vz-audio.yml'
BUILDER = '.github/vz-build.py'
CONC = 4
SLOW = 1.30   # أسرع من المتوسط بـ30% يبقى مقطع مقطوع


def get(url, local):
    if LOCAL:
        with open(os.path.join(LOCAL, local), encoding='utf-8') as f:
            return json.load(f)
    with urllib.request.urlopen(url, timeout=90) as r:
        return json.loads(r.read().decode('utf-8'))


def load_clips():
    had = [x for x in get(HAD_URL, 'hadiths.json')
           if x.get('id') and x.get('text') and x.get('collection') and x.get('number')]
    que = [x for x in get(QUE_URL, 'questions.json')
           if x.get('id') and x.get('q') and x.get('options') and len(x['options']) >= 2]
    clips = [{'id': x['id'], 'text': x['text'], 'kind': 'h'} for x in had]
    # نفس الجملة اللي التطبيق بيقراها: السؤال، وبعده الاختيارات
    clips += [{'id': x['id'], 'text': x['q'] + '. ' + '، أو '.join(x['options']), 'kind': 'q'} for x in que]
    ids = [c['id'] for c in clips]
    assert len(ids) == len(set(ids)), 'ids مش فريدة'
    for i in ids:
        assert all(ch.isalnum() or ch in '-_' for ch in i), 'id مش صالح: ' + i
    print('hadith', len(had), 'questions', len(que), 'clips', len(clips), flush=True)
    assert len(had) >= 29 and len(que) >= 300, 'العدد أقل من المتوقع'
    return clips


def dur(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def paths(cid):
    return os.path.join(RAW, cid + '.mp3'), os.path.join(OUT, cid + '.mp3')


def make_one(cid, text):
    raw, out = paths(cid)
    for _ in range(4):
        try:
            if not (os.path.exists(raw) and os.path.getsize(raw) > 1000):
                asyncio.run(edge_tts.Communicate(text, VOICE, rate=RATE).save(raw))
            r = subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', raw, '-af', AF,
                                '-ac', '1', '-ar', '24000', '-b:a', '24k', out],
                               capture_output=True, text=True)
            if r.returncode == 0 and os.path.getsize(out) > 800:
                return True
            print('ffmpeg fail', cid, (r.stderr or '')[:150], flush=True)
        except Exception as e:
            print('tts fail', cid, str(e)[:150], flush=True)
        try:
            os.remove(raw)
        except OSError:
            pass
        time.sleep(2)
    return False


async def gen_pass(items):
    sem = asyncio.Semaphore(CONC)
    bad = []

    async def one(c):
        async with sem:
            ok = await asyncio.to_thread(make_one, c['id'], c['text'])
            if not ok:
                bad.append(c['id'])

    await asyncio.gather(*[one(c) for c in items])
    print('pass done', len(items), 'failed', len(bad), flush=True)
    if bad:
        raise SystemExit('مقاطع ما اتولدتش: ' + ', '.join(bad[:8]))


def rates(clips):
    out = {}
    for c in clips:
        _, p = paths(c['id'])
        d = dur(p) if os.path.exists(p) else 0.0
        out[c['id']] = (len(c['text']) / d) if d > 0 else 999.0
    return out


def medians(clips, rr):
    m = {}
    for k in set(c['kind'] for c in clips):
        vals = [rr[c['id']] for c in clips if c['kind'] == k]
        m[k] = statistics.median(vals)
    return m


def suspicious(clips, rr, med):
    return [c for c in clips if rr[c['id']] > med[c['kind']] * SLOW]


def build():
    clips = load_clips()
    os.makedirs(RAW, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)
    todo = [c for c in clips if not (os.path.exists(paths(c['id'])[1]) and os.path.getsize(paths(c['id'])[1]) > 800)]
    print('missing', len(todo), flush=True)
    if todo:
        asyncio.run(gen_pass(todo))
    for rnd in range(1, 4):
        rr = rates(clips)
        med = medians(clips, rr)
        bad = suspicious(clips, rr, med)
        print('round', rnd, 'chars/sec median', {k: round(v, 2) for k, v in med.items()},
              'suspicious', len(bad), [c['id'] for c in bad][:8], flush=True)
        if not bad:
            break
        for c in bad:
            for p in paths(c['id']):
                try:
                    os.remove(p)
                except OSError:
                    pass
        asyncio.run(gen_pass(bad))
    rr = rates(clips)
    med = medians(clips, rr)
    left = suspicious(clips, rr, med)
    assert not left, 'مقاطع لسه مقطوعة: ' + ', '.join(c['id'] for c in left[:8])
    total = sum(os.path.getsize(paths(c['id'])[1]) for c in clips)
    print('clips', len(clips), 'total MB', round(total / 1e6, 2),
          'audio min', round(sum(len(c['text']) / rr[c['id']] for c in clips) / 60, 1), flush=True)
    return clips


def patch_index():
    p = 'index.html'
    s = open(p, encoding='utf-8').read()
    edits = []

    player = (
        "/* ---------- أصوات مسجّلة (أحاديث وأسئلة) — بتتحمّل وقت الحاجة ---------- */\n"
        "var VZAU=null;\n"
        "function vzStop(){if(VZAU){try{VZAU.pause();VZAU.currentTime=0;}catch(e){} VZAU=null;}}\n"
        "function vzPlay(id,done){\n"
        "  return new Promise(function(res){\n"
        "    var a;\n"
        "    try{vzStop(); a=new Audio('assets/audio/vz/'+id+'.mp3'); a.preload='auto'; VZAU=a;}\n"
        "    catch(e){res(false);return;}\n"
        "    var settled=false;\n"
        "    a.onended=function(){if(VZAU===a)VZAU=null;if(done)done();};\n"
        "    a.onerror=function(){if(settled)return;settled=true;if(VZAU===a)VZAU=null;res(false);};\n"
        "    var p=a.play();\n"
        "    if(p&&p.then){p.then(function(){if(settled)return;settled=true;res(true);},"
        "function(){if(settled)return;settled=true;if(VZAU===a)VZAU=null;res(false);});}\n"
        "    else{settled=true;res(true);}\n"
        "  });\n"
        "}\n"
    )
    edits.append(("/* ---------- الأحاديث ---------- */", player + "/* ---------- الأحاديث ---------- */"))

    old_h = ("function speakHadith(){\n"
             "  var x=H.cur; if(!x)return;\n"
             "  var ok=ttsSpeak(x.text,function(){\n"
             "    if(H.mode!=='repeat')return;\n"
             "    var secs=Math.max(3,Math.min(12,Math.round(x.text.length/12)));\n"
             "    startHCountdown(secs);\n"
             "  });\n"
             "  if(!ok)toast('مفيش صوت عربي على الجهاز');\n"
             "}")
    new_h = ("function speakHadith(){\n"
             "  var x=H.cur; if(!x)return;\n"
             "  var after=function(){\n"
             "    if(H.mode!=='repeat')return;\n"
             "    var secs=Math.max(3,Math.min(12,Math.round(x.text.length/12)));\n"
             "    startHCountdown(secs);\n"
             "  };\n"
             "  ttsStop();\n"
             "  vzPlay(x.id,after).then(function(ok){\n"
             "    if(ok)return;\n"
             "    if(!ttsSpeak(x.text,after))toast('مفيش صوت عربي على الجهاز');\n"
             "  });\n"
             "}")
    edits.append((old_h, new_h))

    old_q = ("  if(lv===1){\n"
             "    var read=x.q+'. '+x.options.join('، أو ');\n"
             "    ttsSpeak(read);\n"
             "    $('#qSpeak').onclick=function(){ttsSpeak(read);};\n"
             "  }")
    new_q = ("  if(lv===1){\n"
             "    var read=x.q+'. '+x.options.join('، أو ');\n"
             "    var say=function(){\n"
             "      ttsStop();\n"
             "      vzPlay(x.id,function(){}).then(function(ok){if(!ok)ttsSpeak(read);});\n"
             "    };\n"
             "    say();\n"
             "    $('#qSpeak').onclick=say;\n"
             "  }")
    edits.append((old_q, new_q))

    # ترتيب الاختيارات يفضل زي ما هو في الصوت المسجّل (مستوى ١ بيسمع مش بيقرا)
    old_s = "  var x=qShuffle(QS.list[QS.i]); QS.cur=x; QS.answered=false;\n  var lv=level();"
    new_s = ("  var lv=level();\n"
             "  var x=(lv===1?QS.list[QS.i]:qShuffle(QS.list[QS.i])); QS.cur=x; QS.answered=false;")
    edits.append((old_s, new_s))

    edits.append(("$('#back').onclick=function(){ttsStop();go('#/hadith');};",
                  "$('#back').onclick=function(){ttsStop();vzStop();go('#/hadith');};"))
    edits.append(("window.addEventListener('hashchange',function(){try{aStop();}catch(e){} dispatch();",
                  "window.addEventListener('hashchange',function(){try{aStop();}catch(e){} try{vzStop();}catch(e){} dispatch();"))

    edits.append(("(TTS.ok?'الصوت ده صوت الجهاز — مش تسجيل قارئ ولا راوٍ.':'جهازك مش فيه صوت عربي، فممكن القراءة متشتغلش.')",
                  "('الحديث مسجّل بصوت واحد. ولو مقطع مش موجود، هيقراه صوت الجهاز.')"))

    edits.append(("(lv===1?'الأسئلة هتتقرا لك بصوت الجهاز، واختار الإجابة الصح.':'اقرأ السؤال واختار الإجابة الصح.')",
                  "(lv===1?'الأسئلة مسجّلة بصوت واحد. اسمع واختار الإجابة الصح.':'اقرأ السؤال واختار الإجابة الصح.')"))

    for old, new in edits:
        assert s.count(old) == 1, 'المكان مش موجود مرة واحدة: ' + old[:50]
        s = s.replace(old, new)
    open(p, 'w', encoding='utf-8').write(s)
    print('index.html patched', len(edits), 'edits', flush=True)


def patch_sw():
    p = 'sw.js'
    s = open(p, encoding='utf-8').read()
    assert s.count("var CACHE='rayhana-v7';") == 1, 'كاش مش v7'
    s = s.replace("var CACHE='rayhana-v7';", "var CACHE='rayhana-v8';")
    open(p, 'w', encoding='utf-8').write(s)
    print('sw.js -> v8', flush=True)


def main():
    build()
    if os.environ.get('VZ_BUILD_ONLY'):
        print('build only', flush=True); return
    patch_index()
    patch_sw()
    subprocess.run(['git', 'rm', '-q', '-f', WORKFLOW, BUILDER], check=False)
    print('done', flush=True)


main()
