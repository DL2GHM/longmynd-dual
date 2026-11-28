#!/usr/bin/env python3
"""Update the installed Longmynd web spectrum and chat layout."""

import argparse
import ast
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Der Webclient enthält die erwartete Stelle nicht: " + old.splitlines()[0])
    return source.replace(old, new, 1)


def update_display(source):
    if 'id="chatRoster"' in source:
        return source
    source = replace_once(source, '<label for="spectrumSource">Spektrumquelle</label><select id="spectrumSource">',
                          '<select id="spectrumSource" aria-label="Spektrumquelle">')
    source = replace_once(source, '<div id="chatHistory"', '''<div id="chatRoster" class="chat-roster" role="region" aria-label="Beim BATC-Chat angemeldet" hidden>
<span class="chat-roster-label">Online</span><span id="chatRosterNames" tabindex="0"></span>
</div>
<div id="chatHistory"''')
    source = replace_once(source, '</style><main><div id="globalSettings" hidden>', '''
body:not(.video-only) .picture{border-radius:12px;box-shadow:0 0 0 1px #52735b}
#spectrumPanel,#chatPanel{border:1px solid #52735b;border-radius:12px;background:#101914}
#spectrumPanel{position:relative}
#spectrumPanel .spectrum-caption{position:absolute;top:5px;right:7px;z-index:1;padding:0;max-width:calc(100% - 14px);opacity:.48;transition:opacity .15s}
#spectrumPanel .spectrum-caption:hover,#spectrumPanel .spectrum-caption:focus-within{opacity:1}
#spectrumSource{max-width:100%;padding:3px 5px;font-size:11px}
#spectrum{border-radius:11px}
#chatPanel{padding:6px 8px}
.chat-roster{display:flex;align-items:baseline;gap:8px;padding:1px 0 5px;margin-bottom:4px;border-bottom:1px solid #34503c;font:12px/1.5 ui-monospace,monospace}
.chat-roster-label{color:#b0c9b6;flex:none}
#chatRosterNames{min-width:0;white-space:nowrap;overflow-x:auto;color:#ffde2d;scrollbar-width:thin;scrollbar-color:#52735b transparent}
@media(prefers-reduced-motion:reduce){#spectrumPanel .spectrum-caption{transition:none}}
</style><main><div id="globalSettings" hidden>''')
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'CHAT_JS' for target in node.targets))
    js = node.value.value
    js = replace_once(js, "  socket.on('disconnect',()=>{", """  const roster=document.getElementById('chatRoster'),rosterNames=document.getElementById('chatRosterNames');
  function showChatRoster(nicks){
    const names=[...new Set(nicks.filter(name=>typeof name==='string').map(name=>name.trim()).filter(Boolean))];
    const value=names.join(' | ');
    if(rosterNames.textContent!==value)rosterNames.textContent=value;
    roster.hidden=!names.length;
  }
  socket.on('disconnect',()=>{
    showChatRoster([]);""")
    js = replace_once(js, "  socket.on('connect_error',()=>{", "  socket.on('connect_error',()=>{showChatRoster([]);")
    js = replace_once(js, "    const nicks=Array.isArray(data?.nicks)?data.nicks:[];",
                      "    const nicks=Array.isArray(data?.nicks)?data.nicks:[];\n    showChatRoster(nicks);")
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = ['CHAT_JS = '+repr(js)+'\n']
    return ''.join(lines)



def update_spectrum(source):
    source = update_display(source)
    if "const localDisplayGain = 1.32;" in source:
        return source
    source = replace_once(source, '<option value="batc">BATC / AMSAT-UK</option>',
                          '<option value="batc">BATC</option>')
    source = replace_once(source, '<option value="rtl">Lokal · RTL-SDR</option>',
                          '<option value="rtl">LOKAL</option>')
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'SPECTRUM_JS'
                        for target in node.targets))
    js = replace_once(node.value.value,
        "    const y=value=>{\n"
        "      if(!rtl)return bottom-height*Math.max(0,Math.min(1,(value-floor)/(ceiling-floor)));",
        "    const localDisplayGain = 1.32;\n"
        "    const y=value=>{\n"
        "      if(!rtl)return bottom-height*Math.max(0,Math.min(1,(value-floor)/(ceiling-floor)));")
    js = replace_once(js, ":.08+.92*db/rtlTop;",
                      ":Math.min(.94,.08+.92*db/rtlTop*localDisplayGain);")
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = ['SPECTRUM_JS = '+repr(js)+'\n']
    return ''.join(lines)


def update_separators(source):
    source = update_spectrum(source)
    if 'class="section-divider divider-top"' in source:
        return source
    source = replace_once(source, '<div class="channels">',
                          '<div class="section-divider divider-top" aria-hidden="true"></div>\n'
                          '<div class="channels">')
    source = replace_once(source, '<section id="spectrumPanel"',
                          '<div class="section-divider divider-video" aria-hidden="true"></div>\n'
                          '<section id="spectrumPanel"')
    source = replace_once(source, '<section id="chatPanel"',
                          '<div class="section-divider divider-spectrum" aria-hidden="true"></div>\n'
                          '<section id="chatPanel"')
    source = replace_once(source, '</main><script src="hls.min.js">',
                          '<div class="section-divider divider-chat" aria-hidden="true"></div>\n'
                          '</main><script src="hls.min.js">')
    return replace_once(source, '</style><main><div id="globalSettings" hidden>', '''
.section-divider,.channels::after{background:#16221a;border-radius:999px;pointer-events:none}
.section-divider{flex:0 0 7px;margin-block:2px;min-width:0}
.divider-top,.divider-chat{flex-basis:4px}
#spectrumPanel,#chatPanel{margin-top:0}
.channels::after{content:"";position:absolute;inset:0 auto;left:50%;width:7px;transform:translateX(-50%)}
@media(orientation:portrait){
 .channels::after{inset:50% 0 auto;width:auto;height:7px;transform:translateY(-50%)}
}
#spectrumPanel[hidden]+.divider-spectrum,#chatPanel[hidden]+.divider-chat,
body.video-only .section-divider,body.video-only .channels::after{display:none}
</style><main><div id="globalSettings" hidden>''')


def update_roster_colors(source):
    source = update_separators(source)
    if '.chat-roster-call{color:' in source:
        return source
    source = replace_once(source, '.chat-roster-label{color:#b0c9b6;flex:none}',
                          '.chat-roster-label{color:#b0c9b6;flex:none}\n'
                          '.chat-roster-call{color:#d3ef83}')
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'CHAT_JS'
                        for target in node.targets))
    js = replace_once(node.value.value,
        "    if(rosterNames.textContent!==value)rosterNames.textContent=value;",
        """    if(rosterNames.textContent!==value){
      const entries=document.createDocumentFragment();
      names.forEach((name,index)=>{
        if(index)entries.append(' | ');
        const parts=name.match(/^([A-Z0-9/]+)(?=[_ ]|$)(.*)$/i);
        if(!parts||!/[A-Z]/i.test(parts[1])||!/[0-9]/.test(parts[1])){
          entries.append(name);
          return;
        }
        const call=document.createElement('span');
        call.className='chat-roster-call';
        call.textContent=parts[1];
        entries.append(call,parts[2]);
      });
      rosterNames.replaceChildren(entries);
    }""")
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = ['CHAT_JS = '+repr(js)+'\n']
    return ''.join(lines)


def update_source_opacity(source):
    source = update_roster_colors(source)
    previous = 'opacity:.48;transition:opacity .15s}'
    if previous not in source:
        if 'opacity:.14;transition:opacity .12s ease}' in source:
            return source
        raise ValueError("Die Anzeige der Spektrumquelle wurde nicht gefunden.")
    source = replace_once(source, previous, 'opacity:.14;transition:opacity .12s ease}')
    return replace_once(source, '#spectrumPanel .spectrum-caption:focus-within{opacity:1}',
                        '#spectrumPanel .spectrum-caption:focus-within{opacity:1}\n'
                        '@media(hover:none){#spectrumPanel .spectrum-caption{opacity:.38}}')


def update_roster_wrap(source):
    source = update_source_opacity(source)
    if '.chat-roster-entry{' in source:
        return source
    source = replace_once(source, 'id="chatRosterNames" tabindex="0"', 'id="chatRosterNames"')
    source = replace_once(source,
        '#chatRosterNames{min-width:0;white-space:nowrap;overflow-x:auto;color:#ffde2d;scrollbar-width:thin;scrollbar-color:#52735b transparent}',
        '#chatRosterNames{display:flex;flex:1;flex-wrap:wrap;column-gap:.55em;min-width:0;color:#ffde2d}\n'
        '.chat-roster-entry{max-width:100%;overflow-wrap:anywhere}')
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'CHAT_JS'
                        for target in node.targets))
    js = replace_once(node.value.value, """        if(index)entries.append(' | ');
        const parts=name.match(/^([A-Z0-9/]+)(?=[_ ]|$)(.*)$/i);
        if(!parts||!/[A-Z]/i.test(parts[1])||!/[0-9]/.test(parts[1])){
          entries.append(name);
          return;
        }
        const call=document.createElement('span');
        call.className='chat-roster-call';
        call.textContent=parts[1];
        entries.append(call,parts[2]);""", """        if(index)entries.append(' ');
        const entry=document.createElement('span');
        entry.className='chat-roster-entry';
        const parts=name.match(/^([A-Z0-9/]+)(?=[_ ]|$)(.*)$/i);
        if(parts&&/[A-Z]/i.test(parts[1])&&/[0-9]/.test(parts[1])){
          const call=document.createElement('span');
          call.className='chat-roster-call';
          call.textContent=parts[1];
          entry.append(call,parts[2]);
        }else{
          entry.textContent=name;
        }
        if(index<names.length-1)entry.append(' |');
        entries.append(entry);""")
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = ['CHAT_JS = '+repr(js)+'\n']
    return ''.join(lines)


def update_roster_filter(source):
    source = update_roster_wrap(source)
    node = next(node for node in ast.parse(source).body
                if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == 'CHAT_JS'
                        for target in node.targets))
    js = node.value.value
    filter_rule = "name=>name&&!['dbrooke','fl_0'].includes(name.toLowerCase())"
    if filter_rule in js:
        return source
    js = replace_once(js,
        "const names=[...new Set(nicks.filter(name=>typeof name==='string').map(name=>name.trim()).filter(Boolean))];",
        "const names=[...new Set(nicks.filter(name=>typeof name==='string').map(name=>name.trim()).filter("+filter_rule+"))];")
    lines = source.splitlines(keepends=True)
    lines[node.lineno-1:node.end_lineno] = ['CHAT_JS = '+repr(js)+'\n']
    return ''.join(lines)


def installed_webclient():
    result = subprocess.check_output(
        ["systemctl", "show", "longmynd-web.service", "-p", "ExecStart", "--value"], text=True)
    paths = {Path(path) for path in re.findall(r"/[^\s;{}]+/longmynd-browser-[^\s;{}]+\.py", result)}
    paths = {path for path in paths if path.is_file()}
    if len(paths) != 1:
        raise ValueError("Webclient-Pfad bitte als Argument angeben.")
    return paths.pop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("webclient", type=Path, nargs="?")
    args = parser.parse_args()
    path = (args.webclient or installed_webclient()).resolve(strict=True)
    original = path.read_text(encoding="utf-8")
    updated = update_roster_filter(original)
    if updated == original:
        print("Web-Anzeige ist bereits aktualisiert.")
        return
    compile(updated, str(path), "exec")
    owner = path.stat()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w",
                                         prefix=".longmynd-display-", delete=False) as file:
            temporary = Path(file.name)
            file.write(updated)
        shutil.copymode(path, temporary)
        os.chown(temporary, owner.st_uid, owner.st_gid)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print("Web-Anzeige aktualisiert:", path)


if __name__ == "__main__":
    main()
