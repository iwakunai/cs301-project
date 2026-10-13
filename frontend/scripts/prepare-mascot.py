"""Prepare user-supplied artwork for local demo mode; never edits original files."""
from pathlib import Path
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from PIL import Image

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-dir', type=Path, required=True)
    args = parser.parse_args()
    target = Path(__file__).resolve().parents[1] / '.local-mascot'
    target.mkdir(exist_ok=True)
    names = {
        'vault': 'Scrooge Mcduck GIF.gif',
        'portfolio': 'Scrooge Mcduck Trump GIF.gif',
        'money': 'Scrooge Mcduck Money Sticker.gif',
        'celebration': 'Level Up Sticker Sticker by Percolate Galactic.gif',
    }
    inventory = []
    for purpose, name in names.items():
        source = args.source_dir / name
        with Image.open(source) as original:
            durations = []
            frame_count, size, loop = original.n_frames, original.size, original.info.get('loop')
            transparency = 'transparency' in original.info
            selected_frames = []
            for frame in range(frame_count):
                original.seek(frame)
                durations.append(original.info.get('duration', 0))
                # Original displayed frames are decoded; no invented animation.
                if purpose == 'money' or frame == 0:
                    selected_frames.append(frame)
                    name_out = f'{purpose}-{frame}.webp' if purpose == 'money' else f'{purpose}.webp'
                    original.convert('RGBA').save(target / name_out, 'WEBP', lossless=True)
            inventory.append({'file': name, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                'sourceBytes': source.stat().st_size, 'dimensions': size, 'frames': frame_count,
                'durationsMs': durations, 'totalDurationMs': sum(durations), 'loop': loop,
                'sourcePaletteTransparency': transparency, 'selectedFrameIndices': selected_frames,
                'usage': purpose, 'rights': 'User-supplied local academic/demo; commercial character permission unverified'})
    source = args.source_dir / 'icons8-scrooge-mcduck-color.zip'
    with zipfile.ZipFile(source) as archive:
        raw = archive.read('icons8-scrooge-mcduck-48.svg')
        root = ET.fromstring(raw)
        allowed_tags = {'svg', 'path', 'g', 'circle', 'rect', 'ellipse', 'polygon', 'polyline', 'line'}
        allowed_attrs = {'xmlns', 'viewBox', 'width', 'height', 'd', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'opacity', 'fill-rule', 'clip-rule', 'transform', 'cx', 'cy', 'r', 'x', 'y', 'rx', 'ry', 'points', 'x1', 'x2', 'y1', 'y2'}
        for element in root.iter():
            if element.tag.split('}')[-1] not in allowed_tags or any(k not in allowed_attrs for k in element.attrib):
                raise ValueError('Unexpected SVG element/attribute; manual review required')
            if any('url(' in v.lower() or 'javascript:' in v.lower() for v in element.attrib.values()):
                raise ValueError('External/active SVG reference refused')
        if root.get('viewBox') != '0 0 48 48':
            raise ValueError('Unexpected icon viewBox')
        (target / 'icon.svg').write_bytes(raw)
        inventory.append({'file': source.name, 'canonicalEntry': 'icons8-scrooge-mcduck-48.svg',
            'sourceSha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'sourceBytes': source.stat().st_size,
            'canonicalEntrySha256': hashlib.sha256(raw).hexdigest(), 'archiveEntries': archive.namelist(),
            'dimensions': [48, 48], 'frames': 1,
            'source': 'https://icons8.com/icon/g9WlUmKRlfva/scrooge-mcduck',
            'attribution': 'Scrooge Mcduck icon by Icons8', 'rights': 'Attribution provided; underlying character commercial permission unverified'})
    outputs = []
    for file in sorted(target.iterdir()):
        if file.suffix not in {'.svg', '.webp'}:
            continue
        metadata = {'file': file.name, 'bytes': file.stat().st_size,
                    'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}
        if file.suffix == '.webp':
            with Image.open(file) as decoded:
                alpha = decoded.convert('RGBA').getchannel('A').getextrema()
                metadata.update({'dimensions': decoded.size, 'effectiveAlphaRange': alpha,
                                 'hasTransparentPixels': alpha[0] < 255})
        outputs.append(metadata)
    report = {'assets': inventory, 'outputs': outputs, 'demoOnly': True, 'originalsUnchanged': True}
    (target / 'inventory.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'assets': len(inventory), 'optimizedBytes': sum(f['bytes'] for f in outputs), 'demoOnly': True}))

if __name__ == '__main__':
    main()
