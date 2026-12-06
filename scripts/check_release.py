# SPDX-License-Identifier: Apache-2.0
"""Verify a release tag and audit built distributions before publication."""
import argparse
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
import tarfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_PARTS = {
    '.git', '.venv', 'venv', '__pycache__', '.pytest_cache', '.sessions',
    '.nit-cache', 'reports', 'homework', '.DS_Store', '.coverage',
}
ROOT_FILES = {'README.md', 'LICENSE', 'NOTICE', 'pyproject.toml', 'setup.cfg',
              'PKG-INFO', 'MANIFEST.in'}
EGG_INFO_FILES = {'PKG-INFO', 'SOURCES.txt', 'dependency_links.txt',
                  'entry_points.txt', 'requires.txt', 'top_level.txt'}


def ensure_safe_name(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name:
        raise ValueError('An archive contains an unsafe file path')
    if any(part in PRIVATE_PARTS or part.startswith(('.env', '.nit-auth')) for part in path.parts):
        raise ValueError('An archive contains private or generated application data')
    if path.suffix.lower() in {'.xlsx', '.log', '.enc', '.key', '.pem', '.pyc'}:
        raise ValueError('An archive contains a private or generated file type')
    return path


def check_metadata(contents, project):
    metadata = BytesParser().parsebytes(contents)
    if metadata['Name'] != project['name'] or metadata['Version'] != project['version']:
        raise ValueError('Distribution metadata does not match pyproject.toml')
    if metadata['License-Expression'] != 'Apache-2.0':
        raise ValueError('Distribution must declare Apache-2.0')
    for requirement in metadata.get_all('Requires-Dist', []):
        if '@' in requirement:
            raise ValueError('PyPI distributions cannot depend on direct Git or URL requirements')


def check_wheel(archive, project):
    with zipfile.ZipFile(archive) as wheel:
        names = {name for name in wheel.namelist() if not name.endswith('/')}
        for name in names:
            path = ensure_safe_name(name)
            if path.parts[0] == 'nit_tui':
                if len(path.parts) != 2 or path.suffix not in {'.py', '.tcss'}:
                    raise ValueError('Unexpected file inside the application wheel')
            elif not path.parts[0].endswith('.dist-info'):
                raise ValueError('Unexpected top-level content in the wheel')
        metadata_names = [name for name in names if name.endswith('.dist-info/METADATA')]
        if len(metadata_names) != 1:
            raise ValueError('Wheel must contain one package metadata file')
        check_metadata(wheel.read(metadata_names[0]), project)
        required = {'nit_tui/__main__.py', 'nit_tui/app.tcss'}
        if not required.issubset(names):
            raise ValueError('Wheel is missing the entry point or TUI stylesheet')
        for document in ('LICENSE', 'NOTICE'):
            if not any(name.endswith('/licenses/' + document) for name in names):
                raise ValueError('Wheel is missing required license documents')


def check_sdist(archive, project):
    with tarfile.open(archive, 'r:gz') as source:
        members = [member for member in source.getmembers() if not member.isdir()]
        roots = {PurePosixPath(member.name).parts[0] for member in members}
        if len(roots) != 1:
            raise ValueError('Source distribution must have one root directory')
        relative = set()
        for member in members:
            path = ensure_safe_name(member.name)
            if not member.isfile():
                raise ValueError('Source distribution must not contain links or special files')
            path = PurePosixPath(*path.parts[1:])
            relative.add(str(path))
            if len(path.parts) == 1 and path.name in ROOT_FILES:
                continue
            if path.parts[0] in {'nit_tui', 'tests', 'scripts'} and path.suffix in {'.py', '.tcss'}:
                continue
            if len(path.parts) == 2 and path.parts[0].endswith('.egg-info') and path.name in EGG_INFO_FILES:
                continue
            raise ValueError('Source distribution contains files outside the release allowlist')
        if not {'README.md', 'LICENSE', 'NOTICE', 'pyproject.toml', 'PKG-INFO', 'nit_tui/app.tcss'}.issubset(relative):
            raise ValueError('Source distribution is missing required project files')
        root = next(iter(roots))
        metadata = source.extractfile(root + '/PKG-INFO')
        if metadata is None:
            raise ValueError('Source distribution metadata cannot be read')
        check_metadata(metadata.read(), project)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', help='Published release tag, e.g. v0.1.0')
    parser.add_argument('--dist', type=Path, help='Directory containing a built wheel and source archive')
    args = parser.parse_args()
    if not args.tag and not args.dist:
        parser.error('Provide --tag, --dist, or both')
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']
    try:
        if args.tag and args.tag.removeprefix('v') != project['version']:
            raise ValueError('Release tag must equal the package version, optionally prefixed with v')
        if args.dist:
            archives = sorted(path for path in args.dist.iterdir() if path.is_file())
            wheels = [path for path in archives if path.suffix == '.whl']
            sources = [path for path in archives if path.name.endswith('.tar.gz')]
            if len(archives) != 2 or len(wheels) != 1 or len(sources) != 1:
                raise ValueError('Distribution directory must contain exactly one wheel and one source archive')
            check_wheel(wheels[0], project)
            check_sdist(sources[0], project)
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        parser.exit(1, f'Release check failed: {error}\n')
    print('Release version and requested distribution checks passed.')


if __name__ == '__main__':
    main()
