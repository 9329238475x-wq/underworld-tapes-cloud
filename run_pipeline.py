import os, re, json, shutil, socket, subprocess, sys, time
try:
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'): sys.stderr.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

# --- CELL 2 ---
# 🔑 Step 2: Configure 5 Groq API Keys Pool
import shutil
import os, json

GROQ_KEYS = [k.strip() for k in os.environ.get("GROQ_API_KEYS", "").split(",") if k.strip()]

try:
    from kaggle_secrets import UserSecretsClient
    sec = UserSecretsClient()
    if sec.get_secret('GROQ_API_KEYS'):
        GROQ_KEYS = [k.strip() for k in sec.get_secret('GROQ_API_KEYS').split(',') if k.strip()]
except Exception:
    pass

print(f'✓ Loaded {len(GROQ_KEYS)} Groq Keys successfully!')

# --- CELL 3 ---

_WARP_ROTATE_COUNT = 0
def rotate_warp_proxy(max_rotations=4):
    """Regenerates a fresh Cloudflare WARP WireProxy tunnel to escape YouTube bot-guard IP blocks."""
    global _WARP_ROTATE_COUNT
    if _WARP_ROTATE_COUNT >= max_rotations:
        return os.environ.get('WARP_SOCKS_PROXY', '').strip()
    _WARP_ROTATE_COUNT += 1
    try:
        import socket, tarfile, urllib.request
        _wd = Path('/tmp/warp_bin')
        _wd.mkdir(parents=True, exist_ok=True)
        _wg, _wp = _wd / 'wgcf', _wd / 'wireproxy'
        if not (_wg.exists() and _wp.exists()):
            return os.environ.get('WARP_SOCKS_PROXY', '').strip()
        old_ip = os.environ.get('WARP_LAST_IP', '')
        subprocess.run(['pkill', '-f', 'wireproxy'], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.0)
        for fn in ('wgcf-account.toml', 'wgcf-profile.conf', 'wp.conf'):
            try: (_wd / fn).unlink(missing_ok=True)
            except Exception: pass
        subprocess.run([str(_wg), 'register', '--accept-tos'], cwd=str(_wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        subprocess.run([str(_wg), 'generate'], cwd=str(_wd), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
        _wc = _wd / 'wp.conf'
        _wc.write_text((_wd / 'wgcf-profile.conf').read_text(encoding='utf-8') + '\n[Socks5]\nBindAddress = 127.0.0.1:1080\n', encoding='utf-8')
        subprocess.Popen([str(_wp), '-c', str(_wc)], cwd=str(_wd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(15):
            try:
                with socket.create_connection(('127.0.0.1', 1080), timeout=1):
                    break
            except OSError:
                time.sleep(0.5)
        r_ip = requests.get('https://api.ipify.org', proxies={'http': 'socks5h://127.0.0.1:1080', 'https': 'socks5h://127.0.0.1:1080'}, timeout=8)
        if r_ip.status_code == 200 and r_ip.text.strip():
            new_ip = r_ip.text.strip()
            os.environ['WARP_SOCKS_PROXY'] = 'socks5://127.0.0.1:1080'
            os.environ['WARP_LAST_IP'] = new_ip
            print(f'🔄 Rotated Cloudflare WARP IP (#{_WARP_ROTATE_COUNT}): {old_ip or "?"} -> {new_ip}')
            return os.environ['WARP_SOCKS_PROXY']
    except Exception as e:
        print(f'⚠️ WARP rotate note: {str(e)[:120]}')
    return os.environ.get('WARP_SOCKS_PROXY', '').strip()

# 🧠 Step 3: Define Engine Functions (Groq Brain, Subtitle Generator, Downloader, Compositor)
import os, sys, time, json, subprocess, requests, textwrap, re, random
from datetime import datetime, timezone
from pathlib import Path

WORK_DIR = Path('/kaggle/working/output') if (os.name != 'nt' and Path('/kaggle/working').exists()) else Path('output').resolve()
WORK_DIR.mkdir(exist_ok=True, parents=True)

# 🔒 Initialize Verified YouTube Authentication Cookies
COOKIES_DATA = ""
COOKIE_PATH = WORK_DIR / 'cookies.txt'
YT_COOKIES_B64 = "__YT_COOKIES_B64__"
_env_cookies = os.environ.get('YT_COOKIES_TXT', '').strip()
if _env_cookies:
    with open(COOKIE_PATH, 'w', encoding='utf-8') as f:
        f.write(_env_cookies + '\n')
    print(f"🔒 Loaded env YouTube cookies at: {COOKIE_PATH}")
elif YT_COOKIES_B64 and not YT_COOKIES_B64.startswith("__"):
    import base64 as _b64
    with open(COOKIE_PATH, 'w', encoding='utf-8') as f:
        f.write(_b64.b64decode(YT_COOKIES_B64).decode('utf-8').strip() + '\n')
    print(f"🔒 Loaded injected YT_COOKIES_TXT secret at: {COOKIE_PATH}")
else:
    with open(COOKIE_PATH, 'w', encoding='utf-8') as f:
        f.write(COOKIES_DATA.strip() + '\n')

# 1. Groq AI Brain with llama-3.3-70b / llama-3.1-8b multi-model failover
class GroqBrain:
    def __init__(self, keys, models=['llama-3.3-70b-versatile', 'llama-3.1-8b-instant', 'mixtral-8x7b-32768']):
        self.keys = keys
        self.models = models
        self.key_idx = 0

    def _get_key(self):
        k = self.keys[self.key_idx]
        self.key_idx = (self.key_idx + 1) % len(self.keys)
        return k

    def _get_client(self):
        return None

    def call_json(self, sys_p, user_p, temperature=0.5):
        for model in self.models:
            for _ in range(len(self.keys)):
                key = self._get_key()
                headers = {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}
                payload = {
                    'model': model,
                    'messages': [
                        {'role': 'system', 'content': sys_p + '\nOUTPUT ONLY RAW VALID JSON.'},
                        {'role': 'user', 'content': user_p}
                    ],
                    'temperature': temperature,
                    'response_format': {'type': 'json_object'}
                }
                try:
                    r = requests.post('https://api.groq.com/openai/v1/chat/completions', headers=headers, json=payload, timeout=25)
                    if r.status_code in (429, 401, 413):
                        time.sleep(0.5); continue
                    r.raise_for_status()
                    c = r.json()['choices'][0]['message']['content'].strip()
                    if c.startswith('```'):
                        c = '\n'.join([l for l in c.splitlines() if not l.startswith('```')]).strip()
                    return json.loads(c)
                except Exception:
                    time.sleep(0.4)
        return {}

    def select_best_clip(self, condensed_transcript, v_dur=None, min_s=360, max_s=600):
        sys_p = """You are an elite Hollywood documentary editor cutting high-retention viral crime videos for Facebook.
Analyze the transcript and determine:

MISSION 1 - DETECT A GENUINE OPENING SUSPENSE TEASER (ONLY in 0s to 60s):
- A TRUE teaser hook is a jaw-dropping, heart-pounding quote or statement placed before the podcast officially begins (e.g. "He pointed the gun at my head", "I realized the poison was in my drink", "They put a $100,000 hit on me").
- STRICT PROHIBITION (NEVER SELECT AS HOOK):
  * Host welcomes ("Welcome back...", "Today on the show...", "We are joined by...")
  * Podcast introductions, channel logo music, sponsor plugs, credits, or channel plugs.
  * Casual conversation or pleasantries ("How are you doing", "Good to see you").
- CRITICAL RULE: If the first 60 seconds DO NOT have a genuine, heart-stopping dramatic teaser, YOU MUST SET:
  'has_hook': false, 'hook_start': null, 'hook_end': null.
  NEVER force a hook if there isn't a genuinely dramatic one! A clean story without a fake hook is 100x better!

MISSION 2 - PINPOINT WHERE THE REAL, GRIPPING STORY BEGINS:
- Podcasts almost always begin with 1-3 minutes of host welcomes, chit-chat, thanking sponsors, and guest bios.
- STRICTLY SKIP all host greetings, pleasantries, sponsor ads, and introductory banter.
- Identify 'story_start': the EXACT timestamp (typically 60s to 240s) where the guest begins describing the actual shocking crime, incident, confession, betrayal, shoot-out, prison riot, or dramatic real-life event.
- Set 'story_start' at this exact clean sentence boundary where the gripping story takes off.
- Duration must be between 360 seconds (6 minutes) and 600 seconds (10 minutes) so the entire dramatic incident plays completely through its climax.

Return JSON: {'has_hook': bool, 'hook_start': float or null, 'hook_end': float or null, 'story_start': float, 'story_end': float, 'hook_title': str, 'story_reason': str}"""
        transcript_preview = "Transcript:\n" + condensed_transcript[:7000]
        res = self.call_json(sys_p, transcript_preview, temperature=0.2)

        raw_has_hook = bool(res.get('has_hook', False))
        hook_st = res.get('hook_start')
        hook_et = res.get('hook_end')

        has_hook = False
        hook_dur = 0.0
        if raw_has_hook and hook_st is not None and hook_et is not None:
            try:
                hook_st = max(0.0, float(hook_st))
                hook_et = float(hook_et)
                hook_dur = hook_et - hook_st
                if 4.0 <= hook_dur <= 25.0 and hook_et <= 90.0:
                    has_hook = True
            except Exception:
                has_hook = False

        if not has_hook:
            hook_st = 0.0
            hook_et = 0.0
            hook_dur = 0.0

        st = float(res.get('story_start', res.get('start_seconds', 90.0)))
        if st < 45.0: st = 90.0

        target_dur = 480.0
        if v_dur and v_dur > 0:
            available = max(0.0, v_dur - st - 5.0)
            if available < min_s:
                st = max(60.0, v_dur - min_s - 5.0)
                available = v_dur - st - 5.0
            story_dur = min(max_s, max(min_s, min(target_dur, available)))
            et = st + story_dur
        else:
            et = float(res.get('story_end', res.get('end_seconds', st + target_dur)))
            story_dur = et - st
            if story_dur < min_s: story_dur = min_s; et = st + min_s
            elif story_dur > max_s: story_dur = max_s; et = st + max_s

        res['has_hook'] = has_hook
        res['hook_start'] = round(hook_st, 2) if has_hook else None
        res['hook_end'] = round(hook_et, 2) if has_hook else None
        res['hook_duration'] = round(hook_dur, 2) if has_hook else 0.0
        res['story_start'] = round(st, 2)
        res['story_end'] = round(et, 2)
        res['story_duration'] = round(story_dur, 2)
        res['start_seconds'] = res['story_start']
        res['end_seconds'] = res['story_end']
        return res

    def generate_shocking_hook(self, clip_words_text):
        sys_p = """You are an elite viral retention director specializing in true crime and podcast Reels/Shorts with 50M+ views.
Your ONLY mission is to craft an irresistible, psychological scroll-stopping hook that forces viewers to freeze within 0.5 seconds.

RULES:
1. Length: Strictly 10 to 18 words.
2. Put 1-2 shocking power words in ALL CAPS (e.g. MONSTER, THIS LIE, FATAL MISTAKE, NEVER).
3. Use ONLY standard symbols: 😱 or 💀 or ⚠️ (DO NOT use other emojis to avoid rendering issues).
4. NEVER write a boring linear news summary. Open an intense CURIOSITY GAP.
5. Output MUST be valid JSON with key 'shocking_hook'."""
        res = self.call_json(sys_p, f"Transcript:\n{clip_words_text[:3000]}", temperature=0.85)
        return (res.get('shocking_hook') or res.get('hook') or res.get('title') or '').strip()

def sanitize_hook_emojis(text, fallback_title=""):
    if not text:
        vt = fallback_title[:60].strip() if fallback_title else "The Untold Story"
        return f"The SHOCKING truth behind {vt}... 😱⚠️"
    SAFE_EMOJIS = {'😱', '💀', '⚠️', '⚡', '🔥', '💣', '❌', '🛑'}
    cleaned = []
    for ch in text:
        if ord(ch) < 128 or ch in SAFE_EMOJIS or '\u2018' <= ch <= '\u201d' or ch in '—–':
            cleaned.append(ch)
        elif ord(ch) > 128:
            if ch in ('🚨', '🚓', '👮'):
                cleaned.append('⚠️')
            elif ch in ('🩸', '🔪', '⚰️'):
                cleaned.append('💀')
            elif ch in ('🤯', '🤐', '🤫'):
                cleaned.append('😱')
    return ''.join(cleaned).strip()

# 2. YouTube Inspector & Multi-Candidate Sampler (with Cookies)

def probe_youtube_meta(video_url, cookie_path=None):
    """Multi-backend probe returning {'duration': float, 'availability': str, 'is_live': bool} or None."""
    fresh_ci = bool(os.environ.get('YT_COOKIES_TXT', '').strip()) and os.environ.get('LOCAL_PC_MODE') != '1'
    cookie_cmd = ['yt-dlp', *_yt_js_args(), '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', '--remote-components', 'ejs:github', '--cookies', str(cookie_path), video_url] if (cookie_path and Path(cookie_path).exists()) else None
    clean_cmd = ['yt-dlp', *_yt_js_args(), '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', video_url]
    tsuite_cmd = ['yt-dlp', *_yt_js_args(), '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', '--extractor-args', 'youtube:player_client=android_testsuite,ios,android', video_url]

    def _run_yt_probe(cmd, timeout_s=18):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
            if p.returncode == 0 and p.stdout.strip():
                meta = json.loads(p.stdout.strip().splitlines()[-1])
                dur = float(meta.get('duration') or 0.0)
                if dur > 0:
                    return {
                        'duration': dur,
                        'availability': meta.get('availability', 'public'),
                        'is_live': bool(meta.get('is_live') or meta.get('live_status') in ('is_live', 'is_upcoming'))
                    }
        except Exception:
            pass
        return None

    def _run_pytubefix_probe():
        try:
            from pytubefix import YouTube
            for cl in ('ANDROID_VR', 'IOS'):
                try:
                    yt = YouTube(video_url, client=cl, use_po_token=(cl in ('WEB', 'MWEB')))
                    vd = (yt.vid_info or {}).get('videoDetails', {})
                    ps = (yt.vid_info or {}).get('playabilityStatus', {})
                    if ps.get('status') in ('LOGIN_REQUIRED', 'UNPLAYABLE', 'ERROR'):
                        continue
                    dur = float(yt.length or 0.0)
                    if dur > 0:
                        return {'duration': dur, 'availability': 'public', 'is_live': bool(vd.get('isLive'))}
                except Exception:
                    continue
        except Exception:
            pass
        return None

    # On GitHub Actions with fresh Secret cookies, try fresh cookies FIRST; on Kaggle, try cookie-free first!
    if fresh_ci and cookie_cmd:
        res = _run_yt_probe(cookie_cmd, 20)
        if res: return res

    res = _run_yt_probe(clean_cmd, 15)
    if res: return res

    res = _run_pytubefix_probe()
    if res: return res

    _warp_px = os.environ.get('WARP_SOCKS_PROXY', '').strip()
    if _warp_px:  # warp_probe_added
        res = _run_yt_probe(['yt-dlp', *_yt_js_args(), '--proxy', _warp_px, '--no-playlist', '--dump-json', '--no-download', '--no-warnings', '--ignore-no-formats-error', video_url], 20)
        if res: return res
    res = _run_yt_probe(tsuite_cmd, 18)
    if res: return res

    if not fresh_ci and cookie_cmd:
        res = _run_yt_probe(cookie_cmd, 18)
        if res: return res
    return None


def _yt_js_args():
    import shutil
    if shutil.which('deno'): return ['--js-runtimes', 'deno']
    if shutil.which('node'): return ['--js-runtimes', 'node']
    if shutil.which('nodejs'): return ['--js-runtimes', 'nodejs']
    return []

def download_hd_via_cascade(video_url, out_full_path, cookie_path=None, min_bytes=400000):
    """Downloads best <=1080p MP4 using fresh Secret cookies (CI) or clean cookie-free Kaggle + pytubefix + fallbacks."""
    out_p = Path(out_full_path)
    fresh_ci = bool(os.environ.get('YT_COOKIES_TXT', '').strip()) and os.environ.get('LOCAL_PC_MODE') != '1'
    has_cookie = bool(cookie_path and Path(cookie_path).exists())

    def _valid(p=out_p):
        return p.exists() and p.stat().st_size >= min_bytes

    def _run_yt_dl(label, extra_args):
        try:
            cmd = [
                'yt-dlp', '--no-playlist', '--no-warnings', '--newline', '--progress',
                '--continue', '--part', '--retries', '20', '--fragment-retries', '20',
                '--concurrent-fragments', '2', '--http-chunk-size', '10M', '--socket-timeout', '30',
                *_yt_js_args(), *extra_args,
                '-f', 'bv*[vcodec^=avc1][height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]/b/best',
                '--write-info-json', '--no-clean-info-json', '--merge-output-format', 'mp4', '-o', str(out_p), video_url
            ]
            p = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding='utf-8', errors='replace', bufsize=1
            )
            last_p_t = 0.0
            last_line = ''
            t_start = time.time()
            assert p.stdout is not None
            for raw_ln in p.stdout:
                ln = raw_ln.strip()
                if not ln:
                    continue
                if ln.startswith('[download]') and '%' in ln:
                    now_t = time.time()
                    if '100%' in ln or (now_t - last_p_t) >= 1.5:
                        last_p_t = now_t
                        print(ln, flush=True)
                elif 'ERROR:' in ln or 'Got error:' in ln or 'Merging formats' in ln or 'Destination:' in ln:
                    last_line = ln
                    if 'Merging formats' in ln or 'ERROR:' in ln:
                        print(f'ℹ️ yt-dlp[{label}] {ln[:160]}', flush=True)
                if (time.time() - last_p_t) > 240 and last_p_t > 0:
                    p.kill()
                    raise subprocess.TimeoutExpired(cmd, 240)
                if (time.time() - t_start) > 3600:
                    p.kill()
                    raise subprocess.TimeoutExpired(cmd, 3600)
            p.wait(timeout=30)
            if _valid():
                print(f"✓ Downloaded HD source via yt-dlp[{label}] ({out_p.stat().st_size/(1024*1024):.1f} MB)", flush=True)
                return str(out_p)
            if last_line:
                print(f"⚠️ yt-dlp[{label}] note: {last_line[:140]}", flush=True)
        except Exception as e:
            print(f"⚠️ yt-dlp[{label}] exc: {str(e)[:120]}", flush=True)
        return None

    def _run_pytubefix_dl():
        try:
            from pytubefix import YouTube
            v_tmp = out_p.parent / f"_ptv_{int(time.time())}.mp4"
            a_tmp = out_p.parent / f"_pta_{int(time.time())}.m4a"
            for cl in ('ANDROID_VR', 'IOS', 'MWEB', 'WEB', 'ANDROID_CREATOR', 'ANDROID'):
                try:
                    for p in (v_tmp, a_tmp, out_p):
                        if p.exists(): p.unlink()
                    yt = YouTube(video_url, client=cl, use_po_token=(cl in ('WEB', 'MWEB')))
                    v_stream = (
                        yt.streams.filter(adaptive=True, file_extension='mp4', res='1080p').first()
                        or yt.streams.filter(adaptive=True, file_extension='mp4', res='720p').first()
                        or yt.streams.filter(adaptive=True, file_extension='mp4', res='480p').first()
                        or yt.streams.filter(progressive=True, file_extension='mp4').order_by('resolution').desc().first()
                    )
                    if not v_stream:
                        continue
                    if v_stream.is_progressive:
                        v_stream.download(output_path=str(out_p.parent), filename=out_p.name)
                    else:
                        a_stream = (
                            yt.streams.filter(only_audio=True, mime_type='audio/mp4').order_by('abr').desc().first()
                            or yt.streams.filter(only_audio=True).order_by('abr').desc().first()
                        )
                        if not a_stream:
                            continue
                        v_stream.download(output_path=str(out_p.parent), filename=v_tmp.name)
                        a_stream.download(output_path=str(out_p.parent), filename=a_tmp.name)
                        subprocess.run(
                            ['ffmpeg', '-y', '-i', str(v_tmp), '-i', str(a_tmp), '-c:v', 'copy', '-c:a', 'aac', str(out_p)],
                            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                        )
                    if _valid():
                        print(f"✓ Downloaded HD source via pytubefix[{cl}] ({out_p.stat().st_size/(1024*1024):.1f} MB)")
                        return str(out_p)
                except Exception as e:
                    print(f"⚠️ pytubefix[{cl}] note: {str(e)[:120]}")
                finally:
                    for p in (v_tmp, a_tmp):
                        if p.exists():
                            try: p.unlink()
                            except Exception: pass
        except Exception as e:
            print(f"⚠️ pytubefix init note: {e}")
        return None

    # Order attempts dynamically: Fresh Secret cookies first on GitHub Actions; clean cookie-free first on Kaggle!
    if fresh_ci and has_cookie:
        res = _run_yt_dl('secret-cookies+ejs', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
        if res: return res
        res = _run_yt_dl('secret-cookies+mweb', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github', '--extractor-args', 'youtube:player_client=mweb,web'])
        if res: return res

    res = _run_yt_dl('clean', [])
    if res: return res

    _warp_px = os.environ.get('WARP_SOCKS_PROXY', '').strip()
    if _warp_px:
        if has_cookie:
            res = _run_yt_dl('warp+cookies', ['--proxy', _warp_px, '--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
            if res: return res
        res = _run_yt_dl('warp+clean', ['--proxy', _warp_px])
        if res: return res
    # 2026 Hard Anti-Bot Strategy: BotGuard PO-Token + modern fallback clients
    res = _run_yt_dl('pot+mweb_tv_embed', [
        '--extractor-args', 'youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416',
        '--extractor-args', 'youtube:player_client=mweb,tv_downgraded,web_embedded',
    ])
    if res: return res
    if _warp_px:
        res = _run_yt_dl('warp+pot+mweb_tv', [
            '--proxy', _warp_px,
            '--extractor-args', 'youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416',
            '--extractor-args', 'youtube:player_client=mweb,tv_downgraded,web_embedded',
        ])
        if res: return res
    res = _run_pytubefix_dl()
    if res: return res

    res = _run_yt_dl('android_testsuite', ['--extractor-args', 'youtube:player_client=android_testsuite'])
    if res: return res
    _rot_px = rotate_warp_proxy()
    if _rot_px:
        res = _run_yt_dl('warp_rotated+clean', ['--proxy', _rot_px])
        if res: return res
        if has_cookie:
            res = _run_yt_dl('warp_rotated+cookies', ['--proxy', _rot_px, '--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
            if res: return res

    if not fresh_ci and has_cookie:
        res = _run_yt_dl('cookies', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github'])
        if res: return res
        res = _run_yt_dl('cookies+safari', ['--cookies', str(cookie_path), '--remote-components', 'ejs:github', '--extractor-args', 'youtube:player_client=web_safari,web'])
        if res: return res

    return None

def get_candidate_videos(target_channels, posted_history=None):
    print('🔍 Scanning all 30 channels via direct RSS XML feeds for latest episodes & viral views...')
    import requests, re, xml.etree.ElementTree as ET, concurrent.futures, subprocess, json
    from datetime import datetime, timezone

    now_utc = datetime.now(timezone.utc)
    candidates = []

    CHANNEL_FEED_IDS = {
        'https://www.youtube.com/@ianbickCT': 'UCRvVklIft6DMelVW18M0oBw',
        'https://www.youtube.com/@CourtTV': 'UCo5E9pEhK_9kWG7-5HHcyRg',
        'https://www.youtube.com/@LawAndCrime': 'UCz8K1occVvDTYDfFo7N5EZw',
        'https://www.youtube.com/@InsideTrueCrime': 'UC3_qYh4foNgVXI7NzcuxlCA',
        'https://www.youtube.com/@ShawnRyanShowOfficial': 'UCkoujZQZatbqy4KGcgjpVxQ',
        'https://www.youtube.com/@MichaelFranzese': 'UC4xuh0pSLRLhzWGUnpOlvXw',
        'https://www.youtube.com/@officialsammythebull': 'UC2qsQ8pUNhhANzMIy6kha2w',
        'https://www.youtube.com/@JulianDorey': 'UC0A-v_DL-h76F75xik8h03Q',
        'https://www.youtube.com/@vladtv': 'UCg7lal8IC-xPyKfgH4rdUcA',
        'https://www.youtube.com/@EWUBodycam': 'UCRmnt09hfWo6hD574tLVVDQ',
        'https://www.youtube.com/@CodeBlueCam': 'UCCKkuXux09y-TCg-BQxCjNA',
        'https://www.youtube.com/@KendallRae': 'UCKBaL17hXLGJvi2KZKpja5w',
        'https://www.youtube.com/@ThatChapter': 'UCL44k-cLrlsdr7PYuMU4yIw',
        'https://www.youtube.com/@PoliceActivity': 'UCXMYxKMh3prxnM_4kYZuB3g',
        'https://www.youtube.com/@RealStories': 'UCu4XcDBdnZkV6-5z2f16M0g',
        'https://www.youtube.com/@MurdermenPod': 'UCNQrhG9gLTjwJQl91kYheDA',
        'https://www.youtube.com/@TrueCrimeCentral': 'UCFkFUrV28yy4kpg9b6LNhuQ',
        'https://www.youtube.com/@TheInfographicsShow': 'UCfdNM3NAhaBOXCafH7krzrA',
        'https://www.youtube.com/@SoftWhiteUnderbelly': 'UCCvcd0FYi58LwyTQP9LITpA',
        'https://www.youtube.com/@AETV': 'UCNIFiHaLZkYASaWDdkC1njg',
        'https://www.youtube.com/@shaunattwoodOFFICIAL': 'UC0pdktx9M6EcOsRg5LdLlXg',
        'https://www.youtube.com/@dannyjones': 'UCbtV5L8TVB0zQ9khThGApLw',
        'https://www.youtube.com/@FreshOutSeries': 'UCTsGL6oeAKi4lHIMfWwkcyA',
        'https://www.youtube.com/@ThisIsMonsters': 'UC43NNGKNN6I3KqT963L6o6Q',
        'https://www.youtube.com/@AuditTheAudit': 'UCc-0YpRpqgA5lPTpSQ5uo-Q',
        'https://www.youtube.com/@TheCasualCriminalist': 'UCp1tsmksyf6TgKFMdt8-05Q',
        'https://www.youtube.com/@theconnectpod': 'UCU69IWUT8m_qPT01AbelXiA',
        'https://www.youtube.com/@DireTrip': 'UCZKugeKmwAyfJre4pOUsqQA',
        'https://www.youtube.com/@MrBallen': 'UCtPrkXdtCM5DACLufB9jbsA',
        'https://www.youtube.com/@CoffeehouseCrime': 'UCcUf33cEPky2GiWBgOP-jQA'
    }

    def fetch_channel_feed(ch_url):
        clean = ch_url.replace('/videos', '')
        cid = CHANNEL_FEED_IDS.get(clean)
        if not cid:
            return []
        feed_url = f'https://www.youtube.com/feeds/videos.xml?channel_id={cid}'
        channel_videos = []
        rss_ok = False
        for attempt in range(3):
            try:
                rf = requests.get(feed_url, headers={'User-Agent': 'Mozilla/5.0'}, timeout=10)
                if rf.status_code == 200 and rf.content.strip().startswith(b'<'):
                    root = ET.fromstring(rf.content)
                    ns = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015', 'media': 'http://search.yahoo.com/mrss/'}
                    for e in root.findall('atom:entry', ns)[:15]:
                        t = e.find('atom:title', ns).text
                        vid = e.find('yt:videoId', ns).text
                        pub = e.find('atom:published', ns).text
                        dt = datetime.fromisoformat(pub)
                        diff_h = (now_utc - dt).total_seconds() / 3600.0
                        views = 0
                        stat = e.find('.//media:statistics', ns)
                        if stat is not None:
                            try: views = int(stat.attrib.get('views', 0))
                            except Exception: pass
                        channel_videos.append({
                            'url': f'https://www.youtube.com/watch?v={vid}',
                            'title': t,
                            'published': pub,
                            'hours_ago': diff_h,
                            'views': views,
                            'channel': clean
                        })
                    rss_ok = True
                    break
            except Exception:
                pass
            time.sleep(0.7 * (attempt + 1))
        if not rss_ok:
            try:
                p = subprocess.run(['yt-dlp', '--flat-playlist', '--playlist-items', '1-10', '--dump-json', '--no-warnings', f'{clean}/videos'], capture_output=True, text=True, timeout=22)
                for line in p.stdout.splitlines():
                    try:
                        d = json.loads(line)
                        vid = (d.get('id') or '').strip()
                        t = (d.get('title') or '').strip()
                        if not vid or not t or '#short' in t.lower():
                            continue
                        channel_videos.append({
                            'url': f'https://www.youtube.com/watch?v={vid}',
                            'title': t,
                            'duration': float(d.get('duration') or 0.0),
                            'published': '',
                            'hours_ago': 48.0,
                            'views': int(d.get('view_count') or 0),
                            'channel': clean
                        })
                    except Exception:
                        pass
            except Exception:
                pass
        return channel_videos

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        channel_results = list(ex.map(fetch_channel_feed, target_channels))

    all_videos = [item for sub in channel_results if sub for item in sub if item and 'url' in item]
    print(f"\n📊 Total {len(all_videos)} recent videos gathered across all 30 channels.")

    # Tier 1: Fresh <= 8.0h pool
    fresh_8h = [v for v in all_videos if v['hours_ago'] <= 8.0]
    fresh_8h.sort(key=lambda x: x['hours_ago'])

    probe_pool = []
    if fresh_8h:
        print(f"\n🔥 Tier 1 Active: Found {len(fresh_8h)} video(s) uploaded within the last 8 hours!")
        for v in fresh_8h:
            print(f"  • [{v['hours_ago']:.1f}h ago | {v['views']:,} views] {v['title'][:60]} ({v['channel']})")
        probe_pool.extend(fresh_8h)
    else:
        print("\nℹ️ Tier 1 Notice: 0 videos found uploaded within the last 8 hours.")

    # Filter out already-posted Facebook videos FIRST so the top-8 pool NEVER fills up with duplicates!
    if posted_history:
        probe_pool = [v for v in probe_pool if not is_video_already_posted(v['url'], v['title'], posted_history)]

    # Tier 2 (Viral Fallback Pool): Unposted episodes across all 30 channels sorted by HIGHEST VIEWS
    latest_per_ch = {}
    older_unposted = []
    existing_urls = {v['url'] for v in probe_pool}
    for v in all_videos:
        if v['url'] in existing_urls:
            continue
        if posted_history and is_video_already_posted(v['url'], v['title'], posted_history):
            continue
        ch = v['channel']
        if ch not in latest_per_ch or v['hours_ago'] < latest_per_ch[ch]['hours_ago']:
            if ch in latest_per_ch:
                older_unposted.append(latest_per_ch[ch])
            latest_per_ch[ch] = v
        else:
            older_unposted.append(v)

    fallback_ranked = sorted(latest_per_ch.values(), key=lambda x: x['views'], reverse=True)
    older_unposted.sort(key=lambda x: x['views'], reverse=True)

    print(f"\n🚀 Tier 2 (Viral Fallback Pool): Top 5 UNPOSTED highest-viewed episodes across 30 channels:")
    for v in fallback_ranked[:5]:
        print(f"  • [{v['views']:,} views | {v['hours_ago']:.1f}h ago] {v['title'][:60]} ({v['channel']})")

    combined_pool = probe_pool + fallback_ranked + older_unposted

    # Zero-spam 2026 Anti-Bot Mode: NEVER probe 45 watch pages before download!
    # Filter obvious short videos only when flat-playlist already gave a duration, then probe on download shot.
    for item in combined_pool:
        if '#shorts' in item['title'].lower() or '#short' in item['title'].lower():
            continue
        dur_f = float(item.get('duration') or 0.0)
        if dur_f > 0 and dur_f < 420.0:
            continue
        tag = "🔥 <=8h" if item['hours_ago'] <= 8.0 else f"🚀 Viral Fallback ({item['views']:,} views)"
        candidates.append((item['url'], item['title'], dur_f, item['hours_ago'], item['views']))
        print(f"  ✅ Queued [{tag}]: {item['title'][:60]}" + (f" ({dur_f/60:.1f}m)" if dur_f > 0 else ""))
        if len(candidates) >= 24:
            break

    print(f"\n✓ Total {len(candidates)} candidate(s) ready for pipeline.\n")
    return candidates

# 2.5 Facebook Anti-Duplicate Memory Engine
def get_facebook_posted_history(page_id, page_token):
    import re
    print('🔍 Fetching Facebook Page live + scheduled history to prevent duplicate videos...')
    posted_history = set()
    def _ingest_text(t, d):
        t = (t or '').strip().lower()
        d = (d or '').strip().lower()
        if t:
            posted_history.add(t)
            posted_history.add(t[:85])
        if d:
            posted_history.add(d)
            for line in d.splitlines():
                line_l = line.lower()
                if 'original podcast:' in line_l:
                    val = line_l.split('original podcast:', 1)[1].strip()
                    if val:
                        posted_history.add(val)
                if 'source:' in line_l:
                    val = line_l.split('source:', 1)[1].strip()
                    if val:
                        posted_history.add(val)
            for ytid in re.findall(r'(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})', d):
                posted_history.add(ytid.lower())
    try:
        url = f"https://graph.facebook.com/v20.0/{page_id}/videos?fields=id,title,description&limit=250&access_token={page_token}"
        r = requests.get(url, timeout=20)
        data = r.json().get('data', []) if r.status_code == 200 else []
        for item in data:
            _ingest_text(item.get('title', ''), item.get('description', ''))
        sch_u = f"https://graph.facebook.com/v20.0/{page_id}/scheduled_posts?fields=id,message,scheduled_publish_time&limit=100&access_token={page_token}"
        sch_r = requests.get(sch_u, timeout=20)
        sch_data = sch_r.json().get('data', []) if sch_r.status_code == 200 else []
        for sv in sch_data:
            msg = sv.get('message', '') or ''
            first_line = msg.splitlines()[0] if msg else ''
            _ingest_text(first_line, msg)
        print(f"✓ Found {len(data)} live + {len(sch_data)} scheduled Facebook videos ({len(posted_history)} keys).")
    except Exception as e:
        print(f"⚠️ Warning fetching FB history: {e}")
    return posted_history


def get_existing_fb_scheduled_ts(page_id, page_token):
    taken = []
    if not page_id or not page_token:
        return taken
    try:
        u = f"https://graph.facebook.com/v20.0/{page_id}/scheduled_posts?fields=id,scheduled_publish_time&limit=50&access_token={page_token}"
        r = requests.get(u, timeout=15)
        if r.status_code == 200:
            for sv in r.json().get('data', []):
                st = sv.get('scheduled_publish_time')
                if st:
                    taken.append(int(st))
    except Exception:
        pass
    return taken


def pick_next_publish_slot(target_utc_hms, batch_idx, reserved_ts, existing_sched_ts=None, min_lead_min=15, min_gap_hours=3.5):
    from datetime import datetime, timezone, timedelta
    now_utc = datetime.now(timezone.utc)
    now_ts = int(now_utc.timestamp())
    base_day = now_utc.replace(hour=0, minute=0, second=0, microsecond=0)
    all_taken = sorted([int(x) for x in (existing_sched_ts or []) + list(reserved_ts)])
    min_gap_s = int(min_gap_hours * 3600)
    min_lead_s = int(min_lead_min * 60)

    pool = []
    for d_off in range(0, 5):
        day_dt = base_day + timedelta(days=d_off)
        for th, tm in sorted(target_utc_hms):
            pool.append(day_dt.replace(hour=th, minute=tm))
    pool.sort()

    def _is_clear(cand_ts):
        return all(abs(cand_ts - t) >= min_gap_s for t in all_taken)

    if batch_idx == 0 and not reserved_ts:
        passed_today = any(base_day <= dt < now_utc for dt in pool)
        upcoming_slots = [int(dt.timestamp()) for dt in pool if int(dt.timestamp()) >= now_ts + min_lead_s]
        first_upcoming = upcoming_slots[0] if upcoming_slots else (now_ts + min_gap_s + 3600)
        if passed_today and _is_clear(now_ts) and (first_upcoming - now_ts) >= min_gap_s:
            return None

    for dt in pool:
        cand_ts = int(dt.timestamp())
        if cand_ts >= now_ts + min_lead_s and _is_clear(cand_ts):
            return cand_ts

    cand_ts = now_ts + min_lead_s + min_gap_s
    while not _is_clear(cand_ts):
        cand_ts += min_gap_s
    return cand_ts

def is_video_already_posted(v_url, v_title, posted_history):
    import re
    if not posted_history:
        return False
    m_vid = re.search(r'(?:v=|\/shorts\/|youtu\.be\/|\/v\/|\/embed\/)([A-Za-z0-9_-]{11})', v_url)
    vid_id = m_vid.group(1) if m_vid else ''
    
    if vid_id and vid_id.lower() in posted_history:
        return True
    
    vt_clean = re.sub(r'[^a-zA-Z0-9 ]', '', v_title.lower()).strip()
    for entry in posted_history:
        entry_clean = re.sub(r'[^a-zA-Z0-9 ]', '', entry).strip()
        if vt_clean and len(vt_clean) > 8 and (vt_clean in entry_clean or entry_clean in vt_clean):
            return True
        if vid_id and vid_id.lower() in entry:
            return True
    return False


def get_initial_transcript(video_url, work_dir):
    print(f'🎙️ Sampling initial transcript for: {video_url}...')
    import re
    m_vid = re.search(r'(?:v=|\/shorts\/|youtu\.be\/|\/v\/|\/embed\/)([A-Za-z0-9_-]{11})', video_url)
    vid_id = m_vid.group(1) if m_vid else video_url

    # Attempt 1: Fast youtube-transcript-api
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        snippets = None
        try:
            snippets = YouTubeTranscriptApi().fetch(vid_id)
        except Exception:
            try:
                snippets = YouTubeTranscriptApi.get_transcript(vid_id)
            except Exception:
                pass
        if snippets:
            condensed = []
            curr_t = 0.0
            buf = []
            for s in snippets:
                t_start = getattr(s, 'start', None) if hasattr(s, 'start') else s.get('start', 0.0)
                txt = (getattr(s, 'text', None) if hasattr(s, 'text') else s.get('text', '')).strip()
                if txt and txt != '\n' and not txt.startswith('['):
                    if t_start < 120.0:
                        condensed.append(f"[{int(t_start//60):02d}:{int(t_start%60):02d}] {txt}")
                        curr_t = t_start
                        buf = []
                    else:
                        if t_start - curr_t >= 45.0 and buf:
                            joined_b = ' '.join(buf)
                            condensed.append(f"[{int(curr_t//60):02d}:{int(curr_t%60):02d}] {joined_b}")
                            curr_t = t_start
                            buf = [txt]
                        else:
                            buf.append(txt)
            if buf:
                joined_b = ' '.join(buf)
                condensed.append(f"[{int(curr_t//60):02d}:{int(curr_t%60):02d}] {joined_b}")
            res_str = '\n'.join(condensed)[:6500]
            if len(res_str) > 100:
                print(f"✓ Obtained {len(snippets)} snippets via YouTubeTranscriptApi!")
                return res_str
    except Exception as e:
        print(f"⚠️ YouTubeTranscriptApi note: {e}")

    # Attempt 2: yt-dlp auto-subs
    for old_f in work_dir.glob('initial_subs*'):
        try: os.remove(old_f)
        except Exception: pass
    sub_prefix = str(work_dir / 'initial_subs.%(ext)s')
    cmd_subs = [
        'yt-dlp',
        '--write-auto-subs',
        '--sub-lang', 'en,en-orig',
        '--sub-format', 'json3',
        '--skip-download',
        '--no-warnings',
        '-o', sub_prefix,
        video_url
    ]
    try:
        subprocess.run(cmd_subs, capture_output=True, text=True, timeout=35)
    except Exception:
        pass
    json3_files = list(work_dir.glob('initial_subs*.json3'))
    if json3_files:
        try:
            with open(json3_files[0], 'r', encoding='utf-8') as f:
                data = json.load(f)
            events = data.get('events', [])
            condensed = []
            curr_t = 0.0
            buf = []
            for e in events:
                t_start = e.get('tStartMs', 0) / 1000.0
                txt = ''.join([seg.get('utf8', '') for seg in e.get('segs', [])]).strip()
                if txt and txt != '\n' and not txt.startswith('['):
                    if t_start < 120.0:
                        condensed.append(f"[{int(t_start//60):02d}:{int(t_start%60):02d}] {txt}")
                        curr_t = t_start
                        buf = []
                    else:
                        if t_start - curr_t >= 45.0 and buf:
                            joined_b = ' '.join(buf)
                            condensed.append(f"[{int(curr_t//60):02d}:{int(curr_t%60):02d}] {joined_b}")
                            curr_t = t_start
                            buf = [txt]
                        else:
                            buf.append(txt)
            if buf:
                joined_b = ' '.join(buf)
                condensed.append(f"[{int(curr_t//60):02d}:{int(curr_t%60):02d}] {joined_b}")
            return '\n'.join(condensed)[:6000]
        except Exception:
            pass
    return None

# 3. Subtitle Generator with STRICT ZERO-OVERLAP GUARANTEE
def generate_ass_from_whisper_words(words, out_path, top_hook=None, duration_s=None, max_words=3, y_pos=1345):
    def fmt_ass(s):
        h, m, sec, cs = int(s//3600), int((s%3600)//60), int(s%60), int(round((s-int(s))*100))
        return f"{h}:{m:02d}:{sec:02d}.{min(cs, 99):02d}"
    
    chunks = []
    curr = []
    for w in words:
        if not curr:
            curr.append(w)
        else:
            gap = w['start'] - curr[-1]['end']
            dur = w['end'] - curr[0]['start']
            if len(curr) >= max_words or gap > 0.35 or dur > 1.8:
                st = curr[0]['start']
                et = curr[-1]['end']
                chunks.append({'start': st, 'end': et, 'text': ' '.join([x['word'] for x in curr]).upper()})
                curr = [w]
            else:
                curr.append(w)
    if curr:
        chunks.append({'start': curr[0]['start'], 'end': curr[-1]['end'], 'text': ' '.join([x['word'] for x in curr]).upper()})
    
    # STRICT ZERO-OVERLAP GUARANTEE: clamp end time so it never exceeds next start time
    for i in range(len(chunks) - 1):
        if chunks[i]['end'] > chunks[i+1]['start']:
            chunks[i]['end'] = chunks[i+1]['start']
    
    hdr = """[Script Info]
Title: 9:16 Reels Subtitles with Top Shocking Hook
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,65,&H0000FFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,2,0,1,5,3,5,40,40,0,1
Style: TopHook,DejaVu Sans,48,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,1,0,1,5,3,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    if top_hook:
        wrapped_hook = r'\N'.join(textwrap.wrap(top_hook.strip(), width=28))
        end_h_str = fmt_ass(duration_s or 600.0)
        ev.append(f"Dialogue: 1,0:00:00.00,{end_h_str},TopHook,,0,0,0,,{{\\pos(540,290)\\an5\\q2}}{wrapped_hook}")
    
    for c in chunks:
        st = max(0.0, c['start'])
        et = max(0.1, c['end'])
        if (et - st) < 0.12: continue
        ev.append(f"Dialogue: 0,{fmt_ass(st)},{fmt_ass(et)},Default,,0,0,0,,{{\\pos(540,{y_pos})\\c&H00FFFF&}}{c['text']}")
    
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(hdr + '\n'.join(ev) + '\n')
    return out_path

# 4. Authenticated Downloader (Multi-Tier Universal Fallback Cascade)
def get_media_duration(file_path):
    try:
        cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', str(file_path)]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if res.returncode == 0 and res.stdout.strip():
            return float(res.stdout.strip())
    except Exception:
        pass
    return 0.0

def download_clip_section(video_url, start_s, dur_s, out_path):
    print(f'⬇️ Downloading {dur_s/60:.1f}m HD section from: {video_url} ({start_s:.1f}s to {start_s+dur_s:.1f}s)...')
    if os.path.exists(out_path):
        try: os.remove(out_path)
        except Exception: pass

    temp_full = str(Path(out_path).parent / f'temp_full_{int(time.time())}.mp4')
    if os.path.exists(temp_full):
        try: os.remove(temp_full)
        except Exception: pass

    min_sz = 30000 if dur_s < 45 else 400000

    def clean_output_check():
        return os.path.exists(out_path) and os.path.getsize(out_path) > min_sz

    def cut_from_full(src_file):
        if not os.path.exists(src_file) or os.path.getsize(src_file) < 100000:
            return False
        try:
            cmd_cut = [
                'ffmpeg', '-y',
                '-ss', str(start_s),
                '-to', str(start_s + dur_s),
                '-i', src_file,
                '-c:v', 'copy',
                '-c:a', 'copy',
                out_path
            ]
            subprocess.run(cmd_cut, capture_output=True, check=True)
            if clean_output_check():
                return True
        except Exception:
            pass
        try:
            cmd_cut2 = [
                'ffmpeg', '-y',
                '-ss', str(start_s),
                '-to', str(start_s + dur_s),
                '-i', src_file,
                '-c:v', 'libx264', '-preset', 'ultrafast',
                '-c:a', 'aac',
                out_path
            ]
            subprocess.run(cmd_cut2, capture_output=True, check=True)
            if clean_output_check():
                return True
        except Exception:
            pass
        return False

    # Strategy 1 & 2: Multi-backend HD cascade (yt-dlp clean -> pytubefix ANDROID_VR/IOS 1080p -> android_testsuite -> cookies)
    try:
        if download_hd_via_cascade(video_url, temp_full, COOKIE_PATH, min_bytes=400000):
            if cut_from_full(temp_full):
                print(f"✓ HD section extracted cleanly ({os.path.getsize(out_path)/(1024*1024):.2f} MB)")
                return out_path
    except Exception as e:
        print(f"⚠️ Cascade note: {e}")
    finally:
        if os.path.exists(temp_full):
            try: os.remove(temp_full)
            except Exception: pass

    # Strategy 3: Fast Progressive Section Fallback
    cmd3 = [
        'yt-dlp',
        '--no-playlist',
        '--no-warnings',
        '--remote-components', 'ejs:github',
        *(['--cookies', str(COOKIE_PATH)] if os.environ.get('YT_COOKIES_TXT', '').strip() and COOKIE_PATH.exists() else []),
        '--download-sections', f"*{int(start_s)}-{int(start_s + dur_s + 1)}",
        '-S', 'res:1080,ext:mp4:m4a',
        '--merge-output-format', 'mp4',
        '-o', out_path,
        '--force-overwrites',
        video_url
    ]
    try:
        res3 = subprocess.run(cmd3, capture_output=True, text=True, timeout=90)
        if clean_output_check():
            print(f"✓ Section downloaded via Strategy 3: {os.path.getsize(out_path)/(1024*1024):.2f} MB")
            return out_path
        elif res3.returncode != 0:
            print(f"⚠️ Strategy 3 note: {res3.stderr.strip()[:180]}")
    except Exception as e:
        print(f"⚠️ Strategy 3 note: {e}")

    return None

def concatenate_clips(clip1_path, clip2_path, out_path):
    print(f"🔗 Seamlessly stitching Hook ({clip1_path}) [ORIGINAL] + Story ({clip2_path}) [ORIGINAL]...")
    filter_expr = (
        "[0:v]fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1[v0];"
        "[1:v]fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1[v1];"
        "[0:a]aformat=sample_rates=44100:channel_layouts=stereo[a0];"
        "[1:a]aformat=sample_rates=44100:channel_layouts=stereo[a1];"
        "[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]"
    )
    cmd = [
        'ffmpeg', '-y',
        '-i', clip1_path,
        '-i', clip2_path,
        '-filter_complex', filter_expr,
        '-map', '[v]', '-map', '[a]',
        '-c:v', 'libx264', '-preset', 'superfast', '-crf', '20',
        '-c:a', 'aac', '-b:a', '192k',
        out_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_path

def download_youtube_thumbnail(video_url, out_thumb_path):
    print(f'🖼️ Downloading YouTube thumbnail for: {video_url}...')
    import re
    m_vid = re.search(r'(?:v=|\/shorts\/|youtu\.be\/|\/v\/|\/embed\/)([A-Za-z0-9_-]{11})', video_url)
    vid_id = m_vid.group(1) if m_vid else ''
    if not vid_id:
        return None
    for res_name in ['maxresdefault.jpg', 'sddefault.jpg', 'hqdefault.jpg']:
        try:
            url = f"https://i.ytimg.com/vi/{vid_id}/{res_name}"
            r = requests.get(url, timeout=10)
            if r.status_code == 200 and len(r.content) > 5000:
                with open(out_thumb_path, 'wb') as f:
                    f.write(r.content)
                print(f"✓ YouTube thumbnail saved: {out_thumb_path} ({len(r.content)//1024} KB)")
                return out_thumb_path
        except Exception:
            pass
    return None

def render_final_9x16(clip_vid, ass_path, out_final, thumb_img_path=None):
    print('🚀 Rendering Centered 9:16 Video with Bottom Thumbnail Card on CPU...')
    ass_esc = str(Path(ass_path).resolve()).replace('\\', '/').replace(':', '\\:')
    
    if thumb_img_path and os.path.exists(thumb_img_path) and os.path.getsize(thumb_img_path) > 5000:
        filter_str = (
            f"[0:v]scale=1296:864:force_original_aspect_ratio=increase,crop=1080:720,setsar=1,pad=1080:1920:(ow-iw)/2:(oh-ih)/2-40:color=black[bg];"
            f"[1:v]scale=460:260:force_original_aspect_ratio=decrease,pad=464:264:2:2:color=white,setsar=1[thumb];"
            f"[bg][thumb]overlay=x=(W-w)/2:y=1405,ass='{ass_esc}',unsharp=5:5:0.8:5:5:0.4,eq=contrast=1.08:brightness=0.02:saturation=1.12[vout]"
        )
        cmd = [
            'ffmpeg', '-y',
            '-i', clip_vid,
            '-i', thumb_img_path,
            '-filter_complex', filter_str,
            '-map', '[vout]',
            '-map', '0:a',
            '-c:v', 'libx264',
            '-preset', 'superfast',
            '-crf', '20',
            '-pix_fmt', 'yuv420p',
            '-c:a', 'aac',
            '-b:a', '192k',
            out_final
        ]
    else:
        vf = f"scale=1296:864:force_original_aspect_ratio=increase,crop=1080:720,setsar=1,pad=1080:1920:(ow-iw)/2:(oh-ih)/2-40:color=black,ass='{ass_esc}',unsharp=5:5:0.8:5:5:0.4,eq=contrast=1.08:brightness=0.02:saturation=1.12"
        cmd = [
            'ffmpeg', '-y',
            '-i', clip_vid,
            '-vf', vf,
            '-c:v', 'libx264',
            '-preset', 'superfast',
            '-crf', '20',
            '-pix_fmt', 'yuv420p',
            '-c:a', 'aac',
            '-b:a', '192k',
            out_final
        ]
    _run_ffmpeg_live(cmd, src_hint=clip_vid)
    print(f'🎉 Final Video Ready: {out_final} ({os.path.getsize(out_final)//(1024*1024)} MB)')
    return out_final


def _run_ffmpeg_live(cmd, src_hint=None, total_dur_s=0.0):
    """Runs ffmpeg with -progress pipe:1 and prints live [render] % every 2s."""
    dur = float(total_dur_s or 0.0)
    if dur <= 0 and src_hint and os.path.exists(src_hint):
        try:
            _out = subprocess.check_output(
                ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=noprint_wrappers=1:nokey=1', str(src_hint)],
                text=True, timeout=15
            ).strip()
            dur = float(_out)
        except Exception:
            dur = 0.0
    # Inject -progress pipe:1 -nostats -loglevel error right before output file
    prog_cmd = list(cmd[:-1]) + ['-progress', 'pipe:1', '-nostats', '-loglevel', 'error', cmd[-1]]
    p = subprocess.Popen(
        prog_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding='utf-8',
        errors='replace',
        bufsize=1,
    )
    last_t = 0.0
    out_ms = 0
    spd = ''
    def _fmt(sec):
        sec = max(0, int(sec))
        m, s = divmod(sec, 60)
        h, m = divmod(m, 60)
        return f'{h}:{m:02d}:{s:02d}' if h else f'{m:02d}:{s:02d}'
    assert p.stdout is not None
    for ln in p.stdout:
        ln = ln.strip()
        if ln.startswith('out_time_us='):
            try: out_ms = int(ln.split('=', 1)[1]) // 1000
            except Exception: pass
        elif ln.startswith('out_time_ms='):
            try: out_ms = int(ln.split('=', 1)[1]) // 1000
            except Exception: pass
        elif ln.startswith('speed='):
            spd = ln.split('=', 1)[1].strip()
        elif ln.startswith('progress='):
            now_t = time.time()
            cur_s = out_ms / 1000.0
            done_flag = ln.endswith('end')
            if done_flag or (now_t - last_t) >= 2.0:
                last_t = now_t
                if dur > 0:
                    pct = 100.0 if done_flag else min(99.9, (cur_s / dur) * 100.0)
                    print(f'[render] {pct:.1f}% ({_fmt(cur_s)} / {_fmt(dur)}) speed={spd or "..."}', flush=True)
                else:
                    print(f'[render] {_fmt(cur_s)} speed={spd or "..."}', flush=True)
    stderr_txt = p.stderr.read() if p.stderr else ''
    rc = p.wait()
    if rc != 0:
        raise subprocess.CalledProcessError(rc, cmd, stderr=stderr_txt)

# --- CELL 4 ---
# 🎬 Step 4: Fast Full-Video Pipeline (Full Video minus Last 2m • Giant Shadow-Panels Thumbnails • Zero Hook/Whisper • Same YT Title + AI Cleaned Desc)
import os, sys, time, json, subprocess, requests, re, random, smtplib
from datetime import datetime, timezone, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

TARGET_CHANNELS = [
    'https://www.youtube.com/@ianbickCT/videos',
    'https://www.youtube.com/@CourtTV/videos',
    'https://www.youtube.com/@LawAndCrime/videos',
    'https://www.youtube.com/@InsideTrueCrime/videos',
    'https://www.youtube.com/@ShawnRyanShowOfficial/videos',
    'https://www.youtube.com/@MichaelFranzese/videos',
    'https://www.youtube.com/@officialsammythebull/videos',
    'https://www.youtube.com/@JulianDorey/videos',
    'https://www.youtube.com/@vladtv/videos',
    'https://www.youtube.com/@EWUBodycam/videos',
    'https://www.youtube.com/@CodeBlueCam/videos',
    'https://www.youtube.com/@KendallRae/videos',
    'https://www.youtube.com/@ThatChapter/videos',
    'https://www.youtube.com/@PoliceActivity/videos',
    'https://www.youtube.com/@RealStories/videos',
    'https://www.youtube.com/@MurdermenPod/videos',
    'https://www.youtube.com/@TrueCrimeCentral/videos',
    'https://www.youtube.com/@TheInfographicsShow/videos',
    'https://www.youtube.com/@SoftWhiteUnderbelly/videos',
    'https://www.youtube.com/@AETV/videos',
    'https://www.youtube.com/@shaunattwoodOFFICIAL/videos',
    'https://www.youtube.com/@dannyjones/videos',
    'https://www.youtube.com/@FreshOutSeries/videos',
    'https://www.youtube.com/@ThisIsMonsters/videos',
    'https://www.youtube.com/@AuditTheAudit/videos',
    'https://www.youtube.com/@TheCasualCriminalist/videos',
    'https://www.youtube.com/@theconnectpod/videos',
    'https://www.youtube.com/@DireTrip/videos',
    'https://www.youtube.com/@MrBallen/videos',
    'https://www.youtube.com/@CoffeehouseCrime/videos'
]

FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "")
FB_PAGE_ACCESS_TOKEN = os.environ.get("FB_PAGE_ACCESS_TOKEN", "")
ALERT_GMAIL = os.environ.get("ALERT_GMAIL", "")
ALERT_GMAIL_PASS = os.environ.get("ALERT_GMAIL_PASS", "")

DAILY_VIDEO_COUNT = int(os.environ.get('UNDERWORLD_DAILY_COUNT', '3'))
TARGET_UTC_SLOTS = [(2, 0), (10, 0), (18, 0)]  # 07:30 AM, 03:30 PM, 11:30 PM IST
TRIM_END_S = 120.0  # Cut ONLY last 2 minutes

def _regex_clean_desc(raw_desc, channel_names=None):
    txt = str(raw_desc or '')
    # Remove URLs, domains, emails, social handles
    txt = re.sub(r'https?://\S+', '', txt, flags=re.I)
    txt = re.sub(r'\bwww\.\S+', '', txt, flags=re.I)
    txt = re.sub(r'\b(?:youtu\.be|bit\.ly|t\.me|discord\.gg|linktr\.ee|patreon\.com|instagram\.com|twitter\.com|x\.com|facebook\.com|tiktok\.com|gofundme\.com)/\S*', '', txt, flags=re.I)
    txt = re.sub(r'\S+@\S+\.\S+', '', txt)
    txt = re.sub(r'@[A-Za-z0-9_.-]+', '', txt)
    drop_kw = (
        'subscribe', 'patreon', 'merch', 'sponsor', 'discount', 'promo code',
        'use code', 'affiliate', 'follow us', 'follow me', 'business inquir',
        'click the link', 'link in bio', 'link below', 'check out our', 'join our discord',
        'paypal', 'venmo', 'cashapp', 'buy me a coffee', 'sign up for', 'free trial',
        'for licensing', 'support the channel', 'become a member', 'hit the bell',
    )
    names = [n.strip() for n in (channel_names or []) if n and len(n.strip()) >= 3]
    out_lines = []
    for ln in txt.splitlines():
        s = ln.strip()
        low = s.lower()
        if not s:
            if out_lines and out_lines[-1] != '':
                out_lines.append('')
            continue
        if any(k in low for k in drop_kw):
            continue
        for nm in names:
            s = re.sub(re.escape(nm), '', s, flags=re.I)
        s = re.sub(r'\s{2,}', ' ', s).strip(' -|:•')
        if s:
            out_lines.append(s)
    res = '\n'.join(out_lines).strip()
    return res[:3500]


def _load_yt_info_json(dl_path):
    p = Path(dl_path)
    for cand in (p.with_suffix('.info.json'), p.parent / f'{p.stem}.info.json'):
        if cand.exists():
            try:
                return json.loads(cand.read_text(encoding='utf-8', errors='replace'))
            except Exception:
                pass
    return {}


def _ai_clean_description(raw_desc, yt_title, channel_names, groq_keys, fallback_tags):
    cleaned_base = _regex_clean_desc(raw_desc, channel_names)
    if not cleaned_base:
        return f"{yt_title}\n\n{fallback_tags}".strip()
    prompt = (
        "You are cleaning a YouTube video description for Facebook.\n"
        "STRICT RULES:\n"
        "1. Keep the EXACT original meaning, story, and style of the description — DO NOT rewrite or invent facts.\n"
        "2. ONLY REMOVE: all URLs/links/domains, emails, phone numbers, @handles, sponsor/promo/discount/merch/patreon lines, "
        "subscribe/follow/bell calls-to-action, and ALL other creators'/channel/podcast names"
        + (f" (especially: {', '.join(channel_names[:4])})" if channel_names else "")
        + ".\n"
        "3. Return ONLY valid JSON: {\"description\": \"<cleaned text>\"}"
    )
    user_msg = f"Title: {yt_title}\n\nOriginal Description:\n{cleaned_base[:3500]}"
    if groq_keys:
        print("🤖 AI cleaning YouTube description (removing links & other channel names)...", flush=True)
        for key in list(groq_keys):
            for model in ('llama-3.3-70b-versatile', 'llama-3.1-8b-instant'):
                try:
                    r = requests.post(
                        'https://api.groq.com/openai/v1/chat/completions',
                        headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'},
                        json={
                            'model': model,
                            'messages': [{'role': 'system', 'content': prompt}, {'role': 'user', 'content': user_msg}],
                            'temperature': 0.1,
                            'response_format': {'type': 'json_object'},
                        },
                        timeout=25,
                    )
                    if r.status_code == 200:
                        txt = r.json()['choices'][0]['message']['content']
                        parsed = json.loads(txt)
                        ai_desc = str(parsed.get('description', '')).strip()
                        if ai_desc:
                            # Final safety regex pass so ZERO links/names ever leak
                            final_desc = _regex_clean_desc(ai_desc, channel_names)
                            if final_desc:
                                return f"{final_desc}\n\n{fallback_tags}".strip()
                    elif r.status_code in (401, 403):
                        break
                except Exception:
                    continue
    return f"{cleaned_base}\n\n{fallback_tags}".strip()


def _render_shadow_style_9x16(raw_vid, out_final, thumb_img_path=None, trim_end_s=120.0, full_dur_s=0.0):
    """Exact Shadow Panels Hindi 1080x1920 layout — giant full thumbnails top+bottom, ZERO hook text, FULL video minus last 2 mins!"""
    t0 = time.time()
    dur = float(full_dur_s or 0.0)
    if dur <= 0:
        dur = get_media_duration(raw_vid)
    use_dur = max(30.0, dur - float(trim_end_s)) if dur > (float(trim_end_s) + 30.0) else dur
    print(f"🎬 Rendering Fast 1080x1920 (Shadow Panels layout • Full - 2m = {use_dur/60:.1f}m • Zero Hook/Whisper)...", flush=True)
    cap_args = ['-t', f'{use_dur:.2f}'] if use_dur < (dur - 0.5) else []
    bg_png = str(WORK_DIR / '_canvas_bg.png')
    if thumb_img_path and os.path.exists(thumb_img_path) and os.path.getsize(thumb_img_path) > 4000:
        bg_flt = (
            'scale=1080:656:force_original_aspect_ratio=increase:flags=bicubic,'
            'crop=1080:656,setsar=1,split=2[top][bot];'
            'color=c=black:s=1080x608[mid];'
            '[top][mid][bot]vstack=inputs=3,format=yuv420p'
        )
        subprocess.run(['ffmpeg', '-y', '-i', thumb_img_path, '-filter_complex', bg_flt, '-frames:v', '1', bg_png], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        flt = (
            '[0:v]scale=1296:730:force_original_aspect_ratio=increase:flags=bicubic,crop=1080:608,setsar=1[vid];'
            '[1:v][vid]overlay=0:656:repeatlast=1,format=yuv420p[vout]'
        )
        cmd = [
            'ffmpeg', '-y', '-i', raw_vid, '-i', bg_png,
            *cap_args,
            '-filter_complex', flt, '-map', '[vout]', '-map', '0:a?',
            '-c:v', 'libx264', '-preset', 'superfast', '-crf', '20', '-maxrate', '4500k', '-bufsize', '9000k', '-threads', '0',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', '-shortest', out_final
        ]
    else:
        vf = 'scale=1296:730:force_original_aspect_ratio=increase:flags=bicubic,crop=1080:608,setsar=1,pad=1080:1920:0:656:color=black,format=yuv420p'
        cmd = [
            'ffmpeg', '-y', '-i', raw_vid, *cap_args, '-vf', vf,
            '-c:v', 'libx264', '-preset', 'superfast', '-crf', '20', '-maxrate', '4500k', '-bufsize', '9000k', '-threads', '0',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', out_final
        ]
    _run_ffmpeg_live(cmd, src_hint=raw_vid, total_dur_s=use_dur)
    print(f"🎉 Fast 9:16 Video Ready in {time.time() - t0:.1f}s ({os.path.getsize(out_final)/(1024*1024):.1f} MB)", flush=True)
    return out_final, use_dur

fb_posted_history = get_facebook_posted_history(FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN)
existing_sched_ts = get_existing_fb_scheduled_ts(FB_PAGE_ID, FB_PAGE_ACCESS_TOKEN)
candidates = get_candidate_videos(TARGET_CHANNELS, posted_history=fb_posted_history)

used_urls = set()
reserved_ts = []
uploaded_count = 0

def _cleanup_work(clear_parts=True):
    for p in list(WORK_DIR.glob('*')):
        if not p.is_file():
            continue
        if p.name == 'cookies.txt':
            continue
        if not clear_parts and ('.part' in p.name or p.name.startswith('temp_full_dl')):
            continue
        try: p.unlink()
        except Exception: pass

for batch_idx in range(DAILY_VIDEO_COUNT):
    print(f"\n{'='*70}\n🩸 [The Underworld Tapes] Processing Daily Video {batch_idx + 1}/{DAILY_VIDEO_COUNT} (Full - 2m Fast Mode)\n{'='*70}")
    temp_full = str(WORK_DIR / 'temp_full_dl.mp4')
    selected_url = None
    selected_title = None
    selected_dur = 0.0
    yt_info = {}

    for item in candidates:
        if len(item) == 5:
            v_url, v_title, v_dur, v_hours_ago, v_views = item
        elif len(item) == 4:
            v_url, v_title, v_dur, v_hours_ago = item
            v_views = 0
        elif len(item) == 3:
            v_url, v_title, v_dur = item
            v_hours_ago, v_views = 0.0, 0
        else:
            v_url, v_title = item[:2]
            v_dur, v_hours_ago, v_views = 720.0, 0.0, 0

        if v_url in used_urls or is_video_already_posted(v_url, v_title, fb_posted_history):
            continue

        tag = f"🔥 <=8h ({v_hours_ago:.1f}h ago)" if v_hours_ago <= 8.0 else f"🚀 Viral Fallback ({v_views:,} views | {v_hours_ago:.1f}h ago)"
        print(f"🎬 Evaluating candidate [{tag}]: {v_title} ({v_url})")
        # Only remove temp_full when switching to a NEW video candidate (keep .part across retries of same video!)
        _cleanup_work(clear_parts=True)

        dl_full = download_hd_via_cascade(v_url, temp_full, COOKIE_PATH, min_bytes=400000)
        used_urls.add(v_url)
        if not dl_full or not os.path.exists(temp_full):
            print("⚠️ Download failed; cooling down 4s and trying next candidate...")
            time.sleep(4)
            continue

        actual_full_dur = get_media_duration(temp_full)
        if actual_full_dur < 180.0:
            print(f"⚠️ Source too short ({actual_full_dur:.1f}s < 180s), skipping...")
            _cleanup_work(clear_parts=True)
            continue

        yt_info = _load_yt_info_json(temp_full)
        selected_url = v_url
        selected_title = (yt_info.get('title') or v_title).strip()
        selected_dur = actual_full_dur
        print(f"✓ Full video downloaded ({actual_full_dur/60:.1f}m) -> trimming last 2m only!")
        break

    if not selected_url:
        print(f"🛑 No more eligible unposted candidates left for video #{batch_idx + 1}.")
        _cleanup_work(clear_parts=True)
        break

    try:
        thumb_file = str(WORK_DIR / 'thumbnail.jpg')
        download_youtube_thumbnail(selected_url, thumb_file)

        # Clean description with Groq AI (exact YT description minus links & other channel names)
        ch_names = [
            yt_info.get('uploader', ''),
            yt_info.get('channel', ''),
            selected_url.split('@')[-1].split('/')[0] if '@' in selected_url else '',
        ]
        raw_yt_desc = yt_info.get('description', '')
        fb_title = selected_title[:255]
        fb_desc = _ai_clean_description(
            raw_yt_desc,
            selected_title,
            ch_names,
            GROQ_KEYS,
            "#TheUnderworldTapes #TrueCrime #PrisonStories #Documentary #ViralVideo",
        )

        # Fast single-pass render (Shadow Panels layout, ZERO hook text, ZERO Whisper, Full minus last 2 mins)
        final_mp4 = str(WORK_DIR / 'FINAL_FB_REEL_9x16.mp4')
        _, rendered_dur = _render_shadow_style_9x16(
            temp_full, final_mp4, thumb_img_path=thumb_file, trim_end_s=TRIM_END_S, full_dur_s=selected_dur
        )
        # Remove full source immediately to free disk before FB upload
        try:
            if os.path.exists(temp_full):
                os.remove(temp_full)
        except Exception:
            pass

        # Upload with Automatic Target Slot Scheduling
        sched_ts = pick_next_publish_slot(TARGET_UTC_SLOTS, batch_idx, reserved_ts, existing_sched_ts=existing_sched_ts, min_lead_min=15, min_gap_hours=3.5)
        fb_url = f"https://graph.facebook.com/v20.0/{FB_PAGE_ID}/videos"
        fb_video_id = None
        file_size = os.path.getsize(final_mp4)
        print(f"🚀 [Facebook Upload #{batch_idx + 1}] {file_size/(1024*1024):.1f} MB...")
        r_start = requests.post(fb_url, data={'upload_phase': 'start', 'file_size': file_size, 'access_token': FB_PAGE_ACCESS_TOKEN}, timeout=30)
        res_start = r_start.json()
        if r_start.status_code == 200 and 'upload_session_id' in res_start:
            session_id = res_start['upload_session_id']
            video_id = res_start['video_id']
            start_offset = int(res_start.get('start_offset', 0))
            chunk_size = 15 * 1024 * 1024
            with open(final_mp4, 'rb') as f:
                while start_offset < file_size:
                    f.seek(start_offset)
                    chunk = f.read(chunk_size)
                    r_trans = requests.post(fb_url, data={'upload_phase': 'transfer', 'upload_session_id': session_id, 'start_offset': start_offset, 'access_token': FB_PAGE_ACCESS_TOKEN}, files={'video_file_chunk': ('chunk.mp4', chunk, 'application/octet-stream')}, timeout=240)
                    res_trans = r_trans.json()
                    if r_trans.status_code != 200:
                        print(f"❌ Transfer error: {res_trans}")
                        break
                    start_offset = int(res_trans.get('start_offset', start_offset + len(chunk)))
                    print(f"  • Upload progress: {min(100.0, start_offset/file_size*100.0):.1f}%", flush=True)

            if start_offset >= file_size:
                fin_payload = {'upload_phase': 'finish', 'upload_session_id': session_id, 'title': fb_title, 'description': fb_desc, 'access_token': FB_PAGE_ACCESS_TOKEN}
                used_sched = None
                if sched_ts and int(sched_ts) >= int(time.time()) + 660:
                    fin_payload['published'] = 'false'
                    fin_payload['scheduled_publish_time'] = str(int(sched_ts))
                    used_sched = int(sched_ts)
                r_fin = requests.post(fb_url, data=fin_payload, timeout=90).json()
                if not r_fin.get('success') and used_sched:
                    print(f"⚠️ Schedule fallback to immediate ({r_fin})")
                    fin_payload.pop('published', None)
                    fin_payload.pop('scheduled_publish_time', None)
                    used_sched = None
                    r_fin = requests.post(fb_url, data=fin_payload, timeout=90).json()
                if r_fin.get('success'):
                    fb_video_id = video_id
                    uploaded_count += 1
                    reserved_ts.append(used_sched if used_sched else int(time.time()))
                    fb_posted_history.add(selected_title.strip().lower())
                    m_id = re.search(r'(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})', selected_url)
                    if m_id:
                        fb_posted_history.add(m_id.group(1).lower())
                    ist_tz = timezone(timedelta(hours=5, minutes=30))
                    now_ist = datetime.now(ist_tz).strftime("%d %B %Y, %I:%M %p IST")
                    status_lbl = (f"Scheduled -> {datetime.fromtimestamp(used_sched, tz=ist_tz).strftime('%d %b %I:%M %p IST')}" if used_sched else f"LIVE Now ({now_ist})")
                    print(f"🎉 Video #{batch_idx + 1} Done [{status_lbl}]: https://www.facebook.com/{fb_video_id}", flush=True)
                    try:
                        msg = MIMEMultipart("alternative")
                        msg["Subject"] = f"🎬 [The Underworld Tapes #{batch_idx + 1}] {status_lbl} 🩸"
                        msg["From"] = f"The Underworld Tapes <{ALERT_GMAIL}>"
                        msg["To"] = ALERT_GMAIL
                        msg.attach(MIMEText(f"Status: {status_lbl}\nTitle: {fb_title}\nDuration: {rendered_dur/60:.2f} mins (Full - 2m)\nLink: https://www.facebook.com/{fb_video_id}\n\n{fb_desc}", "plain"))
                        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=20) as srv:
                            srv.login(ALERT_GMAIL, ALERT_GMAIL_PASS)
                            srv.sendmail(ALERT_GMAIL, [ALERT_GMAIL], msg.as_string())
                    except Exception as mail_e:
                        print(f"⚠️ Email note: {mail_e}")
                else:
                    print(f"⚠️ Facebook finish warning: {r_fin}")
    finally:
        _cleanup_work(clear_parts=True)

print(f"\n✅ [The Underworld Tapes Daily Batch Complete] Uploaded/Scheduled {uploaded_count}/{DAILY_VIDEO_COUNT} videos!")
try:
    from pathlib import Path as _P
    _P('job_result.json').write_text(json.dumps({'page': 'The Underworld Tapes', 'uploaded': uploaded_count, 'target': DAILY_VIDEO_COUNT}), encoding='utf-8')
except Exception:
    pass
if uploaded_count == 0:
    try:
        _fm = MIMEText(f"The Underworld Tapes uploaded 0/{DAILY_VIDEO_COUNT} videos! Candidates queued: {len(candidates)}")
        _fm['Subject'] = '🚨 [The Underworld Tapes] Pipeline Failed (0 Videos)!'
        _fm['From'] = f"The Underworld Tapes <{ALERT_GMAIL}>"
        _fm['To'] = ALERT_GMAIL
        with smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=20) as _srv:
            _srv.login(ALERT_GMAIL, ALERT_GMAIL_PASS)
            _srv.sendmail(ALERT_GMAIL, [ALERT_GMAIL], _fm.as_string())
    except Exception:
        pass
    sys.exit(2)
