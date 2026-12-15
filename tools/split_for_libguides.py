"""Split the DCDS dashboard into numbered LibGuides pieces.

Usage (from the repository root, after `npm install`):
    python3 tools/split_for_libguides.py dashboard/dcds-dashboard.html libguides [max_chars_per_piece] [--keep-project-copy]

By default the saved copy of the Student Projects data is left out of the pieces (it would add
about seven pieces); the tab still reads the project CSVs live from GitHub. Add
--keep-project-copy to include it as a fallback for when GitHub can't be reached.

LibGuides limits how many characters one Media/Widget item can hold and won't host .html
files, so the dashboard is cut into plain-text pieces (8,000 characters each by default).
Each piece is a small <script> that hands one numbered slice of the dashboard to the page.
Piece 1 also holds the <div id="dcds-dash"> the dashboard appears in, plus the code that
puts the slices back together; it runs as soon as every piece has arrived, so the order
of the pieces on the page doesn't matter. Everything is scoped to #dcds-dash so it can't
change the rest of the guide, and the dashboard code runs in its own private scope so it
can't break the guide's jQuery.

Requires Node.js with terser installed (`npm install` in the repository root).
"""
import json, os, re, subprocess, sys

KEEP_PROJECT_COPY = '--keep-project-copy' in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith('--')]
src, out_dir = args[0], args[1]
LIMIT = int(args[2]) if len(args) > 2 else 8000
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERSER = os.path.join(ROOT, 'node_modules', 'terser', 'bin', 'terser')

page = open(src, encoding='utf-8').read()
fonts = re.findall(r'<link rel="stylesheet"[^>]*>', page)
css = re.search(r'<style>(.*?)</style>', page, re.S).group(1)
markup = page[page.index('<div class="wrap">'):page.index('<script>')]
js = page[page.index('<script>') + 8:page.rindex('</script>')]
if not KEEP_PROJECT_COPY:
    js, n = re.subn(r'const PR_SAVED=\{.*?\}; // saved copy', 'const PR_SAVED={}; // saved copy', js, count=1, flags=re.S)
    assert n <= 1

# ---------- CSS: scope every rule to #dcds-dash, light theme only ----------
css = re.sub(r':root\[data-theme="dark"\]\{.*?\n\}', '', css, flags=re.S)
css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
css = css.replace('html,body{margin:0}', '')

def scope(sel):
    sel = sel.strip()
    if sel in (':root', 'body'): return '#dcds-dash'
    if sel == '*': return '#dcds-dash,#dcds-dash *'
    return '#dcds-dash ' + sel

def scope_block(text):
    out, i = [], 0
    while i < len(text):
        j = text.find('{', i)
        if j < 0: break
        head = text[i:j].strip()
        if head.startswith('@media'):
            depth, k = 1, j + 1
            while depth:
                depth += {'{': 1, '}': -1}.get(text[k], 0); k += 1
            out.append(head + '{' + scope_block(text[j + 1:k - 1]) + '}')
            i = k
        else:
            k = text.find('}', j)
            body = text[j + 1:k]
            out.append(','.join(scope(s) for s in head.split(',')) + '{' + body.strip() + '}')
            i = k + 1
    return ''.join(out)

css = scope_block(css)
# Resets against the guide's own Bootstrap 3 styles, then the dashboard's look
reset = ('#dcds-dash{display:block;padding:16px;border-radius:12px;text-align:left}'
         '#dcds-dash h1,#dcds-dash h2{font-family:var(--sans);color:var(--ink);margin:0;line-height:1.2}'
         '#dcds-dash p{margin:0}#dcds-dash label{margin:0;font-weight:inherit;max-width:none}'
         '#dcds-dash button{line-height:1.3;text-transform:none}#dcds-dash table{background:transparent;margin:0}'
         '#dcds-dash select{height:auto;line-height:1.3}')
css = reset + css
css = re.sub(r'\s*\n\s*', '', css)
css = re.sub(r'\s*([{};,>])\s*', r'\1', css)
css = css.replace('#dcds-dash body', '#dcds-dash').replace('#dcds-dash :root', '#dcds-dash')

# ---------- markup: unique ids, no clash with Bootstrap's .btn ----------
for old in ('tabs', 'tip', 'footer'):
    markup = markup.replace(f'id="{old}"', f'id="dd-{old}"')
    js = js.replace(f'"#{old}', f'"#dd-{old}')
markup = markup.replace('class="btn"', 'class="dd-btn"')
css = css.replace('.btn{', '.dd-btn{').replace('.btn:hover', '.dd-btn:hover')
markup = re.sub(r'<!--.*?-->', '', markup, flags=re.S)
markup = re.sub(r'>\s+<', '><', markup).strip()

# ---------- JS: read tokens from the dashboard div; drop iframe-only code ----------
def must(a, b):
    global js
    assert js.count(a) == 1, (a, js.count(a)); js = js.replace(a, b)
must('const css=v=>getComputedStyle(document.documentElement)', 'const css=v=>getComputedStyle(document.getElementById("dcds-dash"))')
must('function postHeight(){try{parent.postMessage({type:"dcds-dashboard-height",height:document.documentElement.scrollHeight},"*")}catch(e){}}', '')
js = re.sub(r'new ResizeObserver\(postHeight\)[^\n]*\n', '', js)
must('new MutationObserver(render).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});', '')
assert 'postHeight' not in js and 'documentElement' not in js
# Private scope: never touch the guide's own globals (jQuery's $ in particular)
js = '(function(){"use strict";\n' + js + '\n})();'
os.makedirs(out_dir, exist_ok=True)
tmp = os.path.join(out_dir, '_dashboard.js')
open(tmp, 'w', encoding='utf-8').write(js)
try:
    mini = subprocess.run(['node', TERSER, tmp, '--compress', '--mangle', '--ecma', '2020'],
                          capture_output=True, text=True, check=True).stdout
finally:
    os.remove(tmp)

SEP = '␞'
assert SEP not in css + markup + mini
payload = SEP.join([css, markup, mini])

# ---------- split into pieces ----------
def lit(s):  # JS string literal that is safe inside <script>
    return json.dumps(s, ensure_ascii=True).replace('</', '<\\/').replace('<!--', '<\\!--')

def wrap(n, chunk):
    return f'<script>(window.DCDSDASH=window.DCDSDASH||[]).push([{n},{lit(chunk)}]);window.DCDSDASH_GO&&DCDSDASH_GO();</script>'

container = ('<div id="dcds-dash" data-pieces="__N__" style="font:14px/1.45 system-ui,sans-serif;color:#4d5358;padding:16px">'
             'Loading the DCDS statistics dashboard…</div>')
# Piece 1 holds the assembler. Pieces may appear in any order; whichever completes the set builds the dashboard.
GO = ('<script>(function(){var done=false;function el(){return document.getElementById("dcds-dash")}'
      'window.DCDSDASH_GO=function(final){var e=el();if(done||!e)return;var n=+e.getAttribute("data-pieces"),got={},miss=[],i;'
      '(window.DCDSDASH||[]).forEach(function(p){got[p[0]]=p[1]});for(i=1;i<=n;i++)if(!(i in got))miss.push(i);'
      'if(miss.length){if(final)e.textContent="The DCDS dashboard can\u2019t load: piece"+(miss.length>1?"s ":" ")+miss.join(", ")+" of "+n+" "+(miss.length>1?"are":"is")+" missing from this page.";return}'
      'var s="";for(i=1;i<=n;i++)s+=got[i];var d=s.split("\u241e");'
      'if(d.length!==3){e.textContent="The DCDS dashboard can\u2019t load: a piece was changed. Paste the pieces again from the original files.";return}'
      'done=true;e.removeAttribute("style");e.innerHTML="<style>"+d[0]+"</style>"+d[1];'
      'var sc=document.createElement("script");sc.textContent=d[2];e.appendChild(sc)};'
      'window.addEventListener("load",function(){DCDSDASH_GO(true)});})();</script>')
head_extra = ''.join(fonts) + container + GO

def pieces_for(limit):
    out, i, n = [], 0, 1
    while i < len(payload):
        extra = len(head_extra.replace('__N__', '99')) if n == 1 else 0
        lo, hi = 1, len(payload) - i
        while lo < hi:  # largest chunk whose wrapped size fits, leaving room for the header comment
            mid = (lo + hi + 1) // 2
            if len(wrap(n, payload[i:i + mid])) + extra + 200 <= limit: lo = mid
            else: hi = mid - 1
        out.append(payload[i:i + lo]); i += lo; n += 1
    return out

chunks = pieces_for(LIMIT)
N = len(chunks)
for f in os.listdir(out_dir):
    if f.startswith('piece-'): os.remove(os.path.join(out_dir, f))
sizes = []
for k, chunk in enumerate(chunks, 1):
    text = (head_extra.replace('__N__', str(N)) if k == 1 else '') + wrap(k, chunk)
    text = (f'<!-- DCDS statistics dashboard: piece {k} of {N}. All {N} pieces must be on the same page; '
            f'the dashboard appears where piece 1 is. -->\n') + text
    assert len(text) <= LIMIT, (k, len(text))
    open(os.path.join(out_dir, f'piece-{k:02d}-of-{N:02d}.txt'), 'w', encoding='utf-8').write(text)
    sizes.append(len(text))
print(f'{N} pieces, largest {max(sizes)} characters (limit {LIMIT})')
