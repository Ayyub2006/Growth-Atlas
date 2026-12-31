"""Convert a design board (.dc.html) body into a TSX function body, 1:1 (markup + inline styles). Bindings {{x}} -> {v.x}."""
import re, sys, json
from html.parser import HTMLParser

VOID = {"input","br","img","path","circle","rect","polyline","line","ellipse","polygon","stop","meta","link","hr","use"}
SVG_ATTR = {"viewbox":"viewBox","preserveaspectratio":"preserveAspectRatio","stroke-width":"strokeWidth","stroke-dasharray":"strokeDasharray",
 "stroke-linejoin":"strokeLinejoin","stroke-linecap":"strokeLinecap","vector-effect":"vectorEffect","fill-rule":"fillRule","clip-rule":"clipRule",
 "text-anchor":"textAnchor","font-size":"fontSize","font-weight":"fontWeight","stroke-opacity":"strokeOpacity","fill-opacity":"fillOpacity",
 "class":"className","for":"htmlFor","tabindex":"tabIndex","onclick":"onClick","onsubmit":"onSubmit","onchange":"onChange","oninput":"onInput","colspan":"colSpan","rowspan":"rowSpan",
 "readonly":"readOnly","maxlength":"maxLength","autocomplete":"autoComplete","enterkeyhint":"enterKeyHint","stop-color":"stopColor","dominant-baseline":"dominantBaseline"}
LINK = {"Main.dc.html":"main","State.dc.html":"state","City.dc.html":"city","Area.dc.html":"area"}
BIND = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")

class C(HTMLParser):
    def __init__(s):
        super().__init__(convert_charrefs=False); s.out=[]; s.loops=[]; s.on=False; s.depth=0; s.skip=0
    def ref(s, e):
        root=e.split(".")[0]
        if root in ("true","false") or re.match(r"^\d",root): return e
        return e if root in s.loops else "v."+e
    def text_js(s, t):
        parts=[]; last=0
        for m in BIND.finditer(t):
            if m.start()>last: parts.append(t[last:m.start()].replace("`","\\`").replace("${","\\${"))
            parts.append("${"+s.ref(m.group(1))+"}"); last=m.end()
        parts.append(t[last:].replace("`","\\`")); return "`"+"".join(parts)+"`"
    def attr_val(s, name, val):
        if val is None: return "{true}"
        m=BIND.fullmatch(val.strip())
        if m: return "{"+s.ref(m.group(1))+"}"
        if name in ("href",) :
            for k,lk in LINK.items():
                if val.startswith(k): return "{"+f"v.links.{lk}"+(f"+{json.dumps(val[len(k):])}" if val[len(k):] else "")+"}"
        if BIND.search(val): return "{"+s.text_js(val)+"}"
        return json.dumps(val, ensure_ascii=False)
    def style(s, val):
        props=[]
        for decl in [d for d in val.split(";") if d.strip()]:
            k,_,v=decl.partition(":"); k=k.strip(); v=v.strip()
            if k.startswith("--"): key=json.dumps(k)
            else: key=re.sub(r"-([a-z])",lambda m:m.group(1).upper(),k)
            vv=s.text_js(v) if BIND.search(v) else json.dumps(v, ensure_ascii=False)
            props.append(f"{key}:{vv}")
        return "{{"+",".join(props)+"}}"
    def attrs(s, tag, a):
        out=[]
        for n,v in a:
            if n=="hint-placeholder-count": continue
            nn=SVG_ATTR.get(n,n)
            if n=="style": out.append(f"style={s.style(v or '')}")
            elif n=="class": out.append("className="+json.dumps(" ".join("b-"+c for c in (v or "").split())))
            else: out.append(f"{nn}={s.attr_val(nn,v)}")
        return (" "+" ".join(out)) if out else ""
    def handle_starttag(s, tag, a):
        if tag in ("x-dc",): s.on=True; return
        if tag=="helmet": s.skip+=1; return
        if not s.on or s.skip: return
        if tag=="sc-for":
            d=dict(a); lst=BIND.fullmatch(d["list"]).group(1); var=d.get("as","it")
            s.out.append("{"+s.ref(lst)+f".map(({var}: any, {var}_i: number) => (<Fragment key={{{var}_i}}>"); s.loops.append(var); return
        if tag=="sc-if":
            d=dict(a); cond=BIND.fullmatch(d["value"]).group(1)
            s.out.append("{"+s.ref(cond)+" ? (<>"); return
        if tag=="button" and not any(n in ("onclick","type") for n,_ in a):
            a=list(a)+[("disabled",None),("title","Coming soon")]  # no behaviour yet: not focusable, same look
        if tag in VOID: s.out.append(f"<{tag}{s.attrs(tag,a)} />")
        else: s.out.append(f"<{tag}{s.attrs(tag,a)}>")
    def handle_startendtag(s, tag, a):
        if not s.on or s.skip: return
        s.out.append(f"<{tag}{s.attrs(tag,a)} />")
    def handle_endtag(s, tag):
        if tag=="x-dc": s.on=False; return
        if tag=="helmet": s.skip-=1; return
        if not s.on or s.skip: return
        if tag=="sc-for": s.loops.pop(); s.out.append("</Fragment>))}"); return
        if tag=="sc-if": s.out.append("</>) : null}"); return
        if tag in VOID: return
        s.out.append(f"</{tag}>")
    def handle_data(s, d):
        if not s.on or s.skip: return
        if not d.strip(): s.out.append(" " if d and s.out and not s.out[-1].endswith(">") else ""); return
        t=d.replace("{","&#123;").replace("}","&#125;").replace("'","&apos;").replace('"',"&quot;").replace(">","&gt;")
        t=re.sub(r"&#123;&#123;\s*([^&]+?)\s*&#125;&#125;", lambda m:"{"+s.ref(m.group(1))+"}", t)
        s.out.append(t)
    def handle_entityref(s, n):
        if s.on and not s.skip: s.out.append(f"&{n};")
    def handle_charref(s, n):
        if s.on and not s.skip: s.out.append(f"&#{n};")

src=open(sys.argv[1]).read(); name=sys.argv[2]
p=C(); p.feed(src)
body="".join(p.out)
css=re.search(r"<style>(.*?)</style>",src,re.S).group(1)
print(f'''/* GENERATED 1:1 from Nash's reference board {sys.argv[1].split("/")[-1]} (artifact XEPP8vxAxkPN1gf7chV5jW). Do not restyle:
   presentation is fixed by the board; only the values in `v` are live data. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import {{ Fragment }} from "react";

export const {name}_CSS = {json.dumps(css)};

export default function {name}Board({{ v }}: {{ v: any }}) {{
  return (
    <>{body}</>
  );
}}''')
