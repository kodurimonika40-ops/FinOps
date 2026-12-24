import re
def edit(path, fn):
    s = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(fn(s))

def dash(s):
    if 'id="calculator"' in s:
        return s
    s = re.sub(r'<meta http-equiv="refresh"[^>]*>', '', s)
    s = re.sub(r'(<a [^>]*href="#recommendations".*?</a>)',
               r'\1\n<a class="side-link" href="#calculator">₹ <span>Calculator</span></a>', s)
    s = s.replace('</main>', '<section id="calculator"><iframe src="/static/calculator.html" title="Pricing calculator" style="width:100%;height:700px;border:0;background:#fff;color-scheme:light"></iframe></section>\n</main>')
    # reload every 30s, but not while you are using the calculator
    return s.replace('</body>', '<script>setInterval(()=>{if(document.activeElement.tagName!=="IFRAME")location.reload()},30000)</script>\n</body>')

def calc(s):
    if 'localStorage.calc' in s:
        return s
    s = s.replace('list=[];', 'list=JSON.parse(localStorage.calc||"[]");')
    s = s.replace('let total=0,idle=0;', 'localStorage.calc=JSON.stringify(list);let total=0,idle=0;')
    return s.replace(':root{color-scheme:light dark}', ':root{color-scheme:light}')

edit("templates/dashboard.html", dash)
edit("static/calculator.html", calc)
print("calculator added")
