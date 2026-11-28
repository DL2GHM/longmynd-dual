#!/usr/bin/env python3
"""Accept callsign_name in the installed Longmynd web chat."""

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


def update_chat(source):
    assignment = next(node for node in ast.parse(source).body
                      if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == 'CHAT_JS'
                              for target in node.targets))
    js = assignment.value.value
    if 'function normalizeChatName(value)' in js:
        return source
    js = replace_once(js, "const valid=value=>/^[A-Z0-9][A-Z0-9/ -]{1,19}$/.test(value);", """function normalizeChatName(value){
    const nickname=value.trim();
    if(nickname.length<2||nickname.length>20)return '';
    const separator=nickname.indexOf('_');
    if(separator<0){
      const callsign=nickname.toUpperCase();
      return /^[A-Z0-9][A-Z0-9/ -]{1,19}$/.test(callsign)?callsign:'';
    }
    const callsign=nickname.slice(0,separator).toUpperCase();
    const name=nickname.slice(separator+1);
    return /^[A-Z0-9][A-Z0-9/-]{1,19}$/.test(callsign)&&/^[A-Za-z0-9][A-Za-z0-9-]*$/.test(name)
      ?callsign+'_'+name:'';
  }""")
    js = replace_once(js, "let desired=automatic.checked&&valid(callsign.value.trim().toUpperCase())?callsign.value.trim().toUpperCase():'';",
                      "let desired=automatic.checked?normalizeChatName(callsign.value):'';")
    js = replace_once(js, "const value=callsign.value.trim().toUpperCase();",
                      "const value=normalizeChatName(callsign.value);")
    js = replace_once(js, "if(!valid(value)){state('Bitte ein Rufzeichen mit 2–20 Zeichen eingeben');",
                      "if(!value){state('Bitte Rufzeichen oder Rufzeichen_Name eingeben (2–20 Zeichen)');")
    lines=source.splitlines(keepends=True)
    lines[assignment.lineno-1:assignment.end_lineno]=['CHAT_JS = '+repr(js)+'\n']
    return replace_once(''.join(lines), 'placeholder="z. B. DL2GHM"', 'placeholder="z. B. DL2GHM_Martin"')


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
    updated = update_chat(original)
    if updated == original:
        print("Web-Chat ist bereits aktualisiert.")
        return
    compile(updated, str(path), "exec")
    owner = path.stat()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w",
                                         prefix=".longmynd-chat-", delete=False) as file:
            temporary = Path(file.name)
            file.write(updated)
        shutil.copymode(path, temporary)
        os.chown(temporary, owner.st_uid, owner.st_gid)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print("Web-Chat aktualisiert:", path)


if __name__ == "__main__":
    main()
