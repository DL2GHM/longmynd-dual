#!/usr/bin/env python3
"""Update the installed Longmynd web settings and account management."""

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


def update(source):
    if "def android_presence(self, query):" in source:
        return source
    source = replace_once(source, "    def touch(self, visitor, user, now=None):",
                          "    def touch(self, visitor, user, now=None, platform='web'):")
    source = replace_once(source, "role=user['role'] if user else None)",
                          "role=user['role'] if user else None, platform=platform)")
    start = source.index("    def snapshot(self, now=None):", source.index("class OnlineViewers:"))
    end = source.index("\n\nclass ", start)
    source = source[:start] + """    def leave(self, visitor):
        with self.lock:
            self.entries.pop(visitor, None)

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            self.prune(now)
            users = {}
            guests = {'web': 0, 'android': 0}
            for entry in self.entries.values():
                platform = entry['platform']
                if entry['name'] is None:
                    guests[platform] += 1
                    continue
                row = users.setdefault(entry['name'].casefold(), dict(
                    name=entry['name'], role=entry['role'], connections=0, web=0, android=0))
                row[platform] += 1
                row['connections'] += 1
            guest_count = sum(guests.values())
            return dict(users=sorted(users.values(), key=lambda row: row['name'].casefold()),
                        guests=guest_count, web_guests=guests['web'], android_guests=guests['android'],
                        total=guest_count + len(users), active_seconds=self.timeout)
""" + source[end:]
    source = replace_once(source, "    def do_GET(self):\n", """    def android_presence(self, query):
        if not self.control_origin_valid():
            self.json_response(403, dict(error='Unzulässiger Ursprung.'))
            return
        installation = self.headers.get('X-Longmynd-Installation', '')
        if not re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}', installation):
            self.json_response(400, dict(error='Ungültige App-Kennung.'))
            return
        visitor = 'android:' + installation
        user = self.server.accounts.session(self.session_id())
        parameters = parse_qs(query)
        if parameters.get('active') == ['1']:
            self.server.viewers.touch(visitor, user, platform='android')
        else:
            self.server.viewers.leave(visitor)
        response = {}
        if parameters.get('list') == ['1']:
            authorized = self.request_user()
            if authorized and authorized['role'] == 'admin':
                response['viewers'] = self.server.viewers.snapshot()
        self.json_response(200, response)

    def do_GET(self):
""")
    source = replace_once(source, "        if path == '/api/viewers':\n", """        if path == '/api/android-presence':
            self.android_presence(request.query)
            return
        if path == '/api/viewers':
""")
    source = replace_once(source, "        self.send_header('Content-Type', 'application/json')",
                          "        self.send_header('Content-Type', 'application/json')\n"
                          "        self.send_header('Cache-Control', 'no-store')")
    source = replace_once(source, "onlineGuests.textContent='Gäste: '+data.guests;",
                          "onlineGuests.textContent='Gäste: '+data.web_guests+' Web · '+data.android_guests+' Android';")
    source = replace_once(source, "(user.connections>1?' · '+user.connections+' Verbindungen':'')",
                          "(' · '+(user.web&&user.android?'Web · Android':user.android?'Android':'Web'))")
    source = replace_once(source, " aktive Browser · Inaktive Verbindungen nach ", " Zuschauer · Inaktive Verbindungen nach ")
    return source


def update_design(source):
    if 'data-audience-layout="chat"' in source:
        return source
    if 'def android_presence(self, query):' not in source:
        source = update(source)

    start = source.index('.online-viewers{')
    end = source.index('\n\n', start)
    source = source[:start] + """
.online-viewers{margin:10px 0;padding:10px;border:1px solid #385541;border-radius:12px;background:#0c1610;color:#c4e8c9;font-size:13px}
.online-viewers header,.online-viewers li,.online-guests{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.online-viewers header span,.online-viewers small{color:#b0c9b6;font-size:12px}
.online-viewers ul{list-style:none;margin:6px 0;padding:0;max-height:135px;overflow:auto}
.online-viewers li,.online-guests{padding:3px 0;font-family:ui-monospace,Consolas,monospace}
.online-viewers li span:first-child{color:#f0d378;min-width:0;overflow-wrap:anywhere}
.online-viewers li span:last-child,.online-guests span:last-child{text-align:right}
.online-guests{border-top:1px solid #34503c;margin:0;padding-top:7px}
.online-viewers small{display:block;margin-top:5px}.online-viewers small:empty{display:none}
#usersDialog{box-sizing:border-box;width:min(690px,calc(100% - 24px));max-height:calc(100dvh - 24px);overflow:auto;border-radius:16px;padding:clamp(12px,4vw,22px)}
.users-heading,.users-row,.users-actions,.users-list-heading{display:flex;gap:8px;align-items:center;flex-wrap:wrap;justify-content:space-between}
.users-heading h2{margin:0}.users-layout{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:14px}
.users-card{min-width:0;background:#0c1610;border:1px solid #385541;border-radius:12px;padding:12px}
.users-card h3{font-size:14px;font-weight:600;margin:0;color:#d8efdf}
#userList{list-style:none;margin:8px 0 0;padding:0;max-height:290px;overflow:auto}
.users-row{padding:8px 0;border-top:1px solid #294233}.users-row>div{min-width:0}
.users-row strong,.users-row small{display:block;overflow-wrap:anywhere}
.users-row small{color:#a6c3ae;margin-top:3px}.users-row[data-locked] small{color:#eab387}
.users-row[aria-current="true"] strong{color:#f0d378}
#usersForm label:not(.users-active){display:grid;gap:5px}
#usersForm input:not([type="checkbox"]){box-sizing:border-box;width:100%;min-width:0;margin:0}
#usersForm input[readonly]{opacity:.8}
#usersFeedback{margin:10px 0 0;min-height:1.2em;color:#b6d9bf}
@media(max-width:550px){.users-layout{grid-template-columns:1fr}#userList{max-height:170px}}
""" + source[end:]

    start = source.index('<section id="onlineViewers"')
    end = source.index('</section>', start) + len('</section>')
    source = source[:start] + """<section id="onlineViewers" class="online-viewers" data-audience-layout="chat" aria-labelledby="onlineTitle" hidden>
<header><strong id="onlineTitle">Aktuell online</strong><span id="onlineCount"></span></header>
<ul id="onlineUsers"></ul><p class="online-guests"><span>Gäste</span><span id="onlineGuests">…</span></p>
<small id="onlineViewerState" role="status">Wird beim Öffnen aktualisiert.</small>
</section>""" + source[end:]
    start = source.index('<dialog id="usersDialog">')
    end = source.index('</dialog>', start) + len('</dialog>')
    source = source[:start] + """<dialog id="usersDialog" aria-labelledby="usersTitle">
<div class="users-heading"><h2 id="usersTitle">Nutzerverwaltung</h2><button id="usersClose" type="button">Schließen</button></div>
<div class="users-layout">
<section class="users-card" aria-labelledby="usersListTitle">
<div class="users-list-heading"><h3 id="usersListTitle">Konten</h3><button id="userNew" type="button">Neues Konto</button></div>
<ul id="userList"></ul>
</section>
<form id="usersForm" class="users-card" aria-labelledby="userFormTitle">
<h3 id="userFormTitle">Neues Konto</h3>
<label>Benutzername<input id="userName" maxlength="32" required></label>
<label>Passwort<input id="userPassword" type="password" autocomplete="new-password" minlength="8" maxlength="128"></label>
<label class="users-active"><input id="userActive" type="checkbox" checked> Konto aktiv</label>
<div class="users-actions"><button id="userSave" type="submit">Konto anlegen</button></div>
</form>
</div>
<p id="usersFeedback" role="status"></p>
</dialog>""" + source[end:]

    source = replace_once(source, "onlineUsers=document.getElementById('onlineUsers'),",
                          "onlineUsers=document.getElementById('onlineUsers'),onlineCount=document.getElementById('onlineCount'),")
    source = replace_once(source, "onlineUsers.replaceChildren();onlineGuests.textContent='';", 
                          "onlineUsers.replaceChildren();onlineCount.textContent='';onlineGuests.textContent='…';")
    start = source.index("  onlineGuests.textContent=", source.index("async function refreshViewers("))
    end = source.index(" }catch(_)", start)
    source = source[:start] + """  onlineCount.textContent=data.total+' online';
  onlineGuests.textContent=data.web_guests+' Web · '+data.android_guests+' Android';
  onlineUsers.replaceChildren();
  for(const user of data.users){
   const row=document.createElement('li'),name=document.createElement('span'),platform=document.createElement('span');
   name.textContent=user.name;
   platform.textContent=user.web&&user.android?'Web · Android':user.android?'Android':'Web';
   row.append(name,platform);onlineUsers.append(row);
  }
  onlineViewerState.textContent='';
""" + source[end:]

    assignment = next(node for node in ast.parse(source).body
                      if isinstance(node, ast.Assign) and any(
                          isinstance(target, ast.Name) and target.id == 'ACCOUNTS_JS' for target in node.targets))
    js = assignment.value.value
    js = replace_once(js, "  function editUser(user) {", """  function editUser(user) {
    byId('userFormTitle').textContent = user ? 'Konto bearbeiten' : 'Neues Konto';
    byId('userSave').textContent = user ? 'Speichern' : 'Konto anlegen';
    for (const row of byId('userList').children)
      row.setAttribute('aria-current', String(Boolean(user) && row.dataset.name === user.name));""")
    js = replace_once(js, "      row.textContent = user.name + (user.role === 'admin' ? ' · Chef' : user.active ? ' · aktiv ' : ' · gesperrt ');", """      row.className = 'users-row';
      row.dataset.name = user.name;
      row.toggleAttribute('data-locked', !user.active);
      const details = document.createElement('div'), name = document.createElement('strong'), status = document.createElement('small');
      name.textContent = user.name;
      status.textContent = user.role === 'admin' ? 'Chef' : user.active ? 'Aktiv' : 'Gesperrt';
      details.append(name, status);
      row.append(details);""")
    js = replace_once(js, "        button.onclick = () => editUser(user);", """        button.setAttribute('aria-label', user.name + ' bearbeiten');
        button.onclick = () => {editUser(user);byId('userPassword').focus();};""")
    js = replace_once(js, "  byId('userNew').onclick = () => editUser(null);",
                      "  byId('userNew').onclick = () => {editUser(null);byId('userName').focus();};")
    lines = source.splitlines(keepends=True)
    lines[assignment.lineno-1:assignment.end_lineno] = ['ACCOUNTS_JS = ' + repr(js) + '\n']
    return ''.join(lines)


def update_mode_display(source):
    source = update_design(source)
    if 'function receiverModeLabel(scan)' in source:
        return source
    source = replace_once(source, 'let stopped=false;\nasync function refresh(){', """let stopped=false;
function receiverModeLabel(scan){
 if(!scan?.enabled||!scan.automatic)return 'M';
 return scan.mode==='M'?'A (pausiert)':'A';
}
async function refresh(){""")
    source = replace_once(source, "const parts=[(data.scan?.mode || 'M')+' RX '+(index+1)];",
                          "const parts=[receiverModeLabel(data.scan)+' RX '+(index+1)];")
    return replace_once(
        source,
        "badge.title='D: rechnerische Empfangsreserve gegenüber der Referenzschwelle für Modulation/FEC';",
        """badge.title=[data.scan?.text,'D: rechnerische Empfangsreserve gegenüber der Referenzschwelle für Modulation/FEC'].filter(Boolean).join(' · ');""")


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
    updated = update_mode_display(original)
    if updated == original:
        print("Web-Layout ist bereits aktualisiert.")
        return
    compile(updated, str(path), "exec")
    owner = path.stat()
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w",
                                         prefix=".longmynd-viewers-", delete=False) as file:
            temporary = Path(file.name)
            file.write(updated)
        shutil.copymode(path, temporary)
        os.chown(temporary, owner.st_uid, owner.st_gid)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print("Web-Layout aktualisiert:", path)


if __name__ == "__main__":
    main()
