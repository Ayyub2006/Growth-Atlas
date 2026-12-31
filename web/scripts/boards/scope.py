import re,sys,json
out=[]
for name in sys.argv[1:]:
    src=open(f"{name}.tsx").read()
    css=json.loads(re.search(r'_CSS = (".*?");\n',src,re.S).group(1))
    root=f".tpl-{name.lower()}"
    def scope(sel):
        sel=re.sub(r"\.([A-Za-z][\w-]*)", r".b-\1", sel.strip())
        if sel=="body": return root
        return f"{root} {sel}"
    res=[]
    for m in re.finditer(r"([^{}@]+)\{([^{}]*)\}|(@media[^{]+)\{((?:[^{}]*\{[^{}]*\})*)\}",css):
        if m.group(1) is not None:
            res.append(",".join(scope(s) for s in m.group(1).split(","))+"{"+m.group(2)+"}")
        else:
            inner="".join(",".join(scope(s) for s in mm.group(1).split(","))+"{"+mm.group(2)+"}" for mm in re.finditer(r"([^{}]+)\{([^{}]*)\}",m.group(4)))
            res.append(m.group(3)+"{"+inner+"}")
    out.append(f"/* {name}.dc.html */\n"+"\n".join(res))
    src=re.sub(r'export const \w+_CSS = ".*?";\n\n','',src,flags=re.S)
    open(f"{name}.tsx","w").write(src)
print("\n".join(out))
