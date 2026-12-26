#!/usr/bin/env python3
"""Gradle build for Longmynd Mobil. See README.md. GPL-3.0-or-later."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--jdk', type=Path, required=True)
    parser.add_argument('--gradle', default='gradle', help='Gradle 8.11.1 executable')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--keystore', type=Path, help='Optional existing signing keystore')
    parser.add_argument('--alias', help='Signing alias in the existing keystore')
    args = parser.parse_args()
    info = json.loads((ROOT / 'BUILD-INFO.json').read_text(encoding='utf-8'))
    env = os.environ.copy()
    env['ANDROID_HOME'] = env['ANDROID_SDK_ROOT'] = str(args.sdk.resolve())
    env['JAVA_HOME'] = str(args.jdk.resolve())
    env['PATH'] = str(args.jdk.resolve() / 'bin') + os.pathsep + env['PATH']
    tools = args.sdk.resolve() / 'build-tools' / info['build_tools']
    aapt = tools / ('aapt.exe' if os.name == 'nt' else 'aapt')
    java = args.jdk.resolve() / 'bin' / ('java.exe' if os.name == 'nt' else 'java')
    signer = [java, '-jar', tools / 'lib' / 'apksigner.jar']
    gradle = shutil.which(args.gradle, path=env['PATH'])
    if not gradle or not aapt.is_file() or not java.is_file():
        parser.error('Check Gradle, JDK and Android SDK build tools.')
    if args.output.exists():
        parser.error('Output already exists. Choose a new filename.')
    if args.keystore:
        if not args.keystore.is_file() or not args.alias:
            parser.error('Signing requires an existing keystore and --alias.')
        if not env.get('LONGMYND_KEYSTORE_PASSWORD'):
            parser.error('Set LONGMYND_KEYSTORE_PASSWORD for signing.')
    elif args.alias:
        parser.error('--alias requires --keystore.')
    for key in ('LONGMYND_KEYSTORE_PASSWORD', 'LONGMYND_KEY_PASSWORD'):
        env.pop(key, None)
    subprocess.run([gradle, '--no-daemon', ':mobile:assembleRelease'],
                   cwd=ROOT / 'app', env=env, check=True)
    unsigned = ROOT / 'app/mobile/build/outputs/apk/release/mobile-release-unsigned.apk'
    with tempfile.TemporaryDirectory() as td:
        apk = unsigned
        if args.keystore:
            apk = Path(td) / 'signed.apk'
            key_var = ('LONGMYND_KEY_PASSWORD' if os.getenv('LONGMYND_KEY_PASSWORD')
                       else 'LONGMYND_KEYSTORE_PASSWORD')
            subprocess.run([*signer, 'sign', '--ks', args.keystore, '--ks-key-alias', args.alias,
                            '--ks-pass', 'env:LONGMYND_KEYSTORE_PASSWORD',
                            '--key-pass', 'env:' + key_var, '--out', apk, unsigned], check=True)
            subprocess.run([*signer, 'verify', '--print-certs', apk], check=True)
        listing = subprocess.check_output([aapt, 'dump', 'badging', apk], encoding='utf-8')
        package = re.search(r"package: name='([^']+)' versionCode='([^']+)' versionName='([^']+)'", listing)
        if not package or package.groups() != (info['applicationId'], str(info['versionCode']), info['version']):
            raise SystemExit('APK identity differs from BUILD-INFO.json.')
        args.output.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(apk, args.output)
        print('Signed' if args.keystore else 'Unsigned', args.output, hashlib.sha256(apk.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
