import re
import sys
import tarfile
import zipfile
from email import policy
from email.parser import BytesParser
from pathlib import Path


def read_metadata_version(content: bytes) -> str:
    metadata = BytesParser(policy=policy.default).parsebytes(content)
    version = metadata['Version']
    if version is None:
        raise ValueError('Package metadata does not contain a Version field')
    return version


artifact_directory = Path(sys.argv[2]) if len(sys.argv) > 2 else Path('dist')
artifacts = sorted(
    artifact
    for artifact in artifact_directory.iterdir()
    if artifact.name.endswith(('.whl', '.tar.gz'))
)
wheel_artifacts = [artifact for artifact in artifacts if artifact.name.endswith('.whl')]
sdist_artifacts = [
    artifact for artifact in artifacts if artifact.name.endswith('.tar.gz')
]
if len(wheel_artifacts) != 1 or len(sdist_artifacts) != 1:
    raise ValueError('Expected one wheel and one sdist')

versions = []

for artifact in wheel_artifacts:
    with zipfile.ZipFile(artifact) as package:
        metadata_files = [
            name for name in package.namelist() if name.endswith('.dist-info/METADATA')
        ]
        if len(metadata_files) != 1:
            raise ValueError(f'Expected one wheel METADATA file in {artifact}')
        versions.append(read_metadata_version(package.read(metadata_files[0])))

for artifact in sdist_artifacts:
    with tarfile.open(artifact, 'r:gz') as package:
        metadata_files = [
            member
            for member in package.getmembers()
            if member.name.endswith('/PKG-INFO') and member.isfile()
        ]
        if len(metadata_files) != 1:
            raise ValueError(f'Expected one PKG-INFO file in {artifact}')
        metadata_file = package.extractfile(metadata_files[0])
        if metadata_file is None:
            raise ValueError(f'Could not read PKG-INFO in {artifact}')
        versions.append(read_metadata_version(metadata_file.read()))

if len(set(versions)) != 1:
    raise ValueError('Expected one wheel and one sdist with matching package versions')

version = versions[0]
if sys.argv[1] == '--development':
    if re.fullmatch(r'\d+\.\d+\.\d+\.dev\d+', version) is None:
        raise ValueError(f'Expected a PEP 440 development version, got {version}')
elif sys.argv[1] != '--consistent' and version != sys.argv[1]:
    raise ValueError(f'Expected package version {sys.argv[1]}, got {version}')

print(f'Verified distribution version {version}')
