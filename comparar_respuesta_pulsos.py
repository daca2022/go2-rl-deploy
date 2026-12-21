"""Reproduce the short-pulse development comparison, exclusively in MuJoCo."""
import argparse
import json
from pathlib import Path

from comparar_reactivacion import evaluate, reference_drift
from reproducir_mando import BLEND, run_recording, timeline
from transicion_continua import run_case
from transicion_student import ZERO, mean_neutral_target, read_capture

BASELINE = ('raw', 'continuous', 'linear')
CANDIDATE = ('applied', 'restart', 'linear')
VARIANTS = [(history, phase, 'linear') for history in ('raw', 'applied')
            for phase in ('continuous', 'restart', 'freeze', 'reset')]
VARIANTS += [('raw', 'continuous', 'ease-out'), ('applied', 'restart', 'ease-out'),
             ('applied', 'reset', 'ease-out')]


def args_for(config):
    history, phase, curve = config
    return dict(history_mode=history, phase_mode=phase, reactivation_curve=curve, reactivation_s=.1)


def write(path, result):
    path.write_text(json.dumps(result, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('calibration', 'initial', 'remote-csv', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--full', action='store_true', help='Also run the nine other diagnostic variants')
    args = parser.parse_args()
    q1, imu1, c1 = read_capture(args.calibration)
    q2, imu2, c2 = read_capture(args.initial)
    target = mean_neutral_target(q1, imu1, BLEND)
    data = timeline(args.remote_csv)
    args.out.mkdir(parents=True, exist_ok=False)
    drift = reference_drift(data, q2, imu2, target, args.out/'centered')
    result = {'scope': 'simulation_only_development', 'reactivation_s': .1,
              'initial_and_return_blend_s': BLEND, 'variants': {}, 'protocol_3s': {}, 'sensitivity': {}}
    for config in VARIANTS if args.full else [BASELINE, CANDIDATE]:
        name = '-'.join(config)
        run = run_recording(q2, imu2, c1, c2, target, data, args.out/name, **args_for(config))
        run['metrics'] = evaluate(run, drift)
        write(args.out/name/'summary.json', run)
        result['variants'][name] = run
        print(name, json.dumps(run['metrics']), flush=True)
    shifted = [(data['segments'][0][0], [ZERO]*10 + data['segments'][0][1])] + data['segments'][1:]
    for config in (BASELINE, CANDIDATE):
        name = '-'.join(config)
        for key, q, quat, segments in [('protocol_3s', q2, imu2, None),
                                        ('capture1', q1, imu1, data['segments']),
                                        ('shift_200ms', q2, imu2, shifted)]:
            directory = args.out/f'{key}-{name}'
            directory.mkdir()
            run = run_case(q, quat, directory, 'stiffness', target, BLEND, False,
                           command_segments=segments, **args_for(config))
            write(directory/'summary.json', run)
            if key == 'protocol_3s':
                result[key][name] = run
            else:
                result['sensitivity'][f'{key}-{name}'] = run
    write(args.out/'summary.json', result)
    print('Resumen:', args.out/'summary.json')


if __name__ == '__main__':
    main()
