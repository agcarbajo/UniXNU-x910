"""Validate an observed EFI report before using it as XNU ADT input."""
import argparse
import json
from pathlib import Path
import re


def validate(text):
    fields = {}
    for line in text.splitlines():
        if not re.fullmatch(r'[a-z0-9_]+=0x[0-9a-fA-F]+', line):
            raise ValueError('Malformed preflight field')
        name, value = line.split('=')
        if name in fields:
            raise ValueError('Duplicate preflight field: '+name)
        fields[name] = int(value, 16)
    def need(name):
        if name not in fields:
            raise ValueError('Missing field: '+name)
        return fields[name]
    if need('format_version') != 1:
        raise ValueError('Unknown report version')
    for name in ('gop_status', 'memory_map_status', 'window_allocate_status', 'window_free_status'):
        if need(name) != 0:
            raise ValueError(name+' did not succeed')
    if need('current_el') not in (1, 2) or not 1000 <= need('cntfrq_hz') <= 1000000000:
        raise ValueError('Unsupported execution level or counter frequency')
    base = need('window_base')
    size = need('requested_window_bytes')
    if base == 0 or base % 0x200000 or size != 0x20000000:
        raise ValueError('Expected a 2 MiB aligned, 512 MiB tested window')
    count = need('memory_map_count')
    if not 0 < count <= 512 or need('memory_map_stride') < 40:
        raise ValueError('Invalid memory map geometry')
    descriptors = []
    for i in range(count):
        item = {key: need(f'memory_{i}_{key}') for key in ('type', 'base', 'pages', 'attributes')}
        if item['base'] % 4096 or not 0 < item['pages'] or item['base']+item['pages']*4096 > 1 << 64:
            raise ValueError('Invalid memory descriptor')
        descriptors.append(item)
    ordered = sorted(descriptors, key=lambda item: item['base'])
    for previous, current in zip(ordered, ordered[1:]):
        if previous['base']+previous['pages']*4096 > current['base']:
            raise ValueError('Overlapping memory descriptors')
    cursor = base
    for item in ordered:
        end = item['base']+item['pages']*4096
        if item['type'] == 7 and item['base'] <= cursor < end:
            cursor = end
            if cursor >= base+size:
                break
    if cursor < base+size:
        raise ValueError('Test window crosses a hole or non-conventional memory')
    width, height, stride = (need('gop_'+name) for name in ('width', 'height', 'pixels_per_scanline'))
    if min(width, height) == 0 or width > stride or need('gop_framebuffer_bytes') < stride*height*4:
        raise ValueError('Invalid GOP geometry')
    if need('gop_pixel_format') not in (0, 1):
        raise ValueError('GOP format needs an explicit XNU pixel layout adaptation')
    midr = need('midr_el1')
    return {
        'format_version': 1, 'current_el': need('current_el'),
        'cntfrq_hz': need('cntfrq_hz'), 'midr_el1': hex(midr),
        'cpu_implementer': hex((midr >> 24) & 0xff), 'cpu_part': hex((midr >> 4) & 0xfff),
        'boot_cpu_affinity': hex(need('mpidr_el1') & 0xff00ffffff),
        'tested_window': {'base': base, 'bytes': size},
        'gop': {name: need('gop_'+name) for name in ('framebuffer_base', 'framebuffer_bytes',
                'width', 'height', 'pixels_per_scanline', 'pixel_format')},
        'memory_descriptors': descriptors,
        'xnu_entered': False,
        'note': 'The tested allocation was freed. DarwinBoot must allocate its own window at each boot.'
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = validate(args.report.read_text(encoding='ascii'))
    args.output.write_text(json.dumps(result, indent=2)+'\n')
    print(args.output)
