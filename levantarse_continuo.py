"""Reconstruct the lying Go2 from saved physical captures; closed-loop MuJoCo only."""
import argparse
from contextlib import nullcontext
import csv
import json
from pathlib import Path
import time

import mujoco
import numpy as np

from a2_policy import PERIOD, JOINT_NAMES, policy_spec, verified_file
from transicion_student import StandingSimulation, mean_neutral_target, read_capture, trial
from transicion_continua import HoldStiffness, STIFFNESS_FACTOR, hold, snapshot

REST_S = .4
RISE_S = 3.
SETTLE_S = 1.
BLEND_S = .5


def initial_capture(path):
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    first = float(rows[0]["pc_time_s"])
    rest = [r for r in rows if float(r["pc_time_s"])-first <= 1.]
    q = np.array([json.loads(r["q_sdk_in_actor_order_rad"]) for r in rest])
    dq = np.array([json.loads(r["dq_sdk_in_actor_order_rad_s"]) for r in rest])
    quat = np.array([json.loads(r["imu_wxyz"]) for r in rest])
    if len(rest) < 20 or not np.isfinite(np.concatenate((q,dq,quat),axis=1)).all():
        raise ValueError("Invalid stationary capture")
    if abs(dq).max() > .3:
        raise ValueError("The initial second is not stationary")
    quat[quat @ quat[-1] < 0.] *= -1
    orientation = np.median(quat, axis=0)
    orientation /= np.linalg.norm(orientation)
    return np.median(q,axis=0), orientation, len(rest)


def rise(sim, start_q, stand_q, output, viewer):
    model, data = sim.model, sim.data
    total = REST_S+RISE_S+SETTLE_S
    expected = round(total/PERIOD)
    rest_contacts, early_contacts, late_contacts = set(), set(), set()
    peak_force, peak_penetration, peak_tilt = 0.,0.,0.
    first_clear = None
    max_joint_speed = 0.
    rows = []
    status = "complete"
    initial = snapshot(sim)
    weight = float(sum(model.body_mass[sim.base:])*abs(model.opt.gravity[2]))
    with output.open("x", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["phase", "progress", *initial.keys(),
            "peak_nonfoot_normal_force_n", "peak_nonfoot_penetration_m", "max_abs_dq_rad_s"])
        writer.writeheader()
        for i in range(expected):
            if viewer is not None and not viewer.is_running():
                status = "viewer_closed"
                break
            started = time.perf_counter()
            elapsed = i*PERIOD
            progress = float(np.clip((elapsed-REST_S)/RISE_S,0.,1.))
            blend = progress**3*(10.-15.*progress+6.*progress**2)
            target = start_q+(stand_q-start_q)*blend
            phase = "lying_settle" if elapsed<REST_S else "rise" if progress<1. else "standing_settle"
            cycle_contacts = set()
            cycle_force, cycle_penetration = 0.,0.
            with viewer.lock() if viewer is not None else nullcontext():
                data.ctrl[sim.aids] = target
                for _ in range(sim.actor.spec["decimation"]):
                    mujoco.mj_step(model,data)
                    if not np.isfinite(data.qpos).all() or not np.isfinite(data.qvel).all():
                        raise RuntimeError("Nonfinite physics")
                    c = sim.contacts()
                    cycle_contacts.update(c["nonfoot"])
                    peak_tilt = max(peak_tilt,sim.tilt_deg())
                    max_joint_speed = max(max_joint_speed,float(np.max(np.abs(data.qvel[sim.vids]))))
                    force = 0.
                    for j, contact in enumerate(data.contact):
                        for ground, robot in ((contact.geom1,contact.geom2),(contact.geom2,contact.geom1)):
                            if model.geom_bodyid[ground] == sim.terrain and model.geom_bodyid[robot] >= sim.base and robot not in sim.feet:
                                wrench = np.zeros(6)
                                mujoco.mj_contactForce(model,data,j,wrench)
                                force += max(0.,float(wrench[0]))
                                cycle_penetration = max(cycle_penetration,max(0.,-float(contact.dist)))
                    cycle_force = max(cycle_force,force)
                row = snapshot(sim)
            if phase == "lying_settle":
                rest_contacts.update(cycle_contacts)
            elif progress < .5:
                early_contacts.update(cycle_contacts)
            else:
                late_contacts.update(cycle_contacts)
            if progress >= .5 and first_clear is None and not cycle_contacts:
                first_clear = row["t_s"]
            peak_force = max(peak_force,cycle_force)
            peak_penetration = max(peak_penetration,cycle_penetration)
            writer.writerow({"phase":phase,"progress":progress,**row,
                "peak_nonfoot_normal_force_n":cycle_force,
                "peak_nonfoot_penetration_m":cycle_penetration,
                "max_abs_dq_rad_s":max_joint_speed})
            rows.append(row)
            if viewer is not None:
                viewer.sync()
                time.sleep(max(0.,PERIOD-(time.perf_counter()-started)))
            if peak_tilt > 30.:
                status = "excessive_tilt"
                break
    final = rows[-1] if rows else initial
    tail = rows[-round(.5/PERIOD):]
    qerror = float(np.max(np.abs(np.degrees(data.qpos[sim.qids]-stand_q))))
    stable = bool(tail) and all(len(r["contacts"]["feet"])==4 and not r["contacts"]["nonfoot"] for r in tail)
    # The low starting height and contacts during the lying support phase are expected.
    passed = (status=="complete" and len(rows)==expected and not late_contacts and
              stable and peak_tilt<=15. and qerror<=5. and final["base_xyz_m"][2]>=.28
              and np.linalg.norm(data.qvel[:2])<=.03 and np.linalg.norm(data.qvel[sim.vids])<=.3)
    return {"status":"passed" if passed else "failed", "termination":status,
        "initial":initial,"final":final,"duration_s":len(rows)*PERIOD,
        "rest_support_contacts":sorted(rest_contacts),"early_lift_contacts":sorted(early_contacts),
        "new_contacts_early":sorted(early_contacts-rest_contacts), "late_nonfoot_contacts":sorted(late_contacts),
        "first_clear_after_half_s":first_clear,"max_tilt_deg":peak_tilt,"max_joint_speed_rad_s":max_joint_speed,
        "peak_nonfoot_normal_force_n":peak_force,"peak_nonfoot_penetration_m":peak_penetration,
        "robot_weight_n":weight,"peak_nonfoot_normal_force_weight_ratio":peak_force/weight,
        "final_joint_error_max_deg":qerror,"last_half_second_four_feet":stable,
        "criterion":"Full rise, no nonfoot contact after halfway, tilt <=15 deg, height >=0.28 m, final error <=5 deg, stable four feet in last 0.5 s, final base/joint speeds <=0.03 m/s and 0.3 rad/s. Early contacts and forces are diagnostic."}


def run(path, neutral, out, view):
    raw_q, initial_quat, count = initial_capture(path)
    stand, stand_quat, capture = read_capture(path)
    return run_reference(raw_q, initial_quat, count, stand, stand_quat,
                         capture["csv_sha256"], neutral, out, view)


def run_reference(raw_q, initial_quat, count, stand, stand_quat, capture_sha256, neutral, out, view):
    # Use real MJCF limits. Physical crouch calves exceed these by a few degrees.
    limits_model = mujoco.MjModel.from_binary_path(str(verified_file(policy_spec("student"),"go2-p0.mjb")))
    ids = [limits_model.joint(name).id for name in JOINT_NAMES]
    limits = limits_model.jnt_range[ids]
    start_q = np.clip(raw_q, limits[:,0],limits[:,1])
    sim = StandingSimulation(start_q,initial_quat)
    support = HoldStiffness(sim,STIFFNESS_FACTOR)
    support.set(STIFFNESS_FACTOR)
    context = nullcontext(None)
    if view:
        from mujoco.viewer import launch_passive
        context = launch_passive(sim.model,sim.data)
    events = [{"phase":"lying","t_s":float(sim.data.time)}]
    standing = walking = None
    activation = None
    with context as viewer:
        if viewer is not None:
            with viewer.lock():
                viewer.cam.type=mujoco.mjtCamera.mjCAMERA_TRACKING
                viewer.cam.trackbodyid=sim.base
                viewer.cam.distance=2.
        lifted = rise(sim,start_q,stand,out/"rise.csv",viewer)
        events.append({"phase":"rise_end","status":lifted["status"],"t_s":float(sim.data.time)})
        if lifted["status"] == "passed":
            # Update the reference only. MjData, velocity, contacts and time are retained.
            sim.initial_q = stand.copy()
            standing = hold(sim,out/"fixstand.csv",viewer)
            events.append({"phase":"FixStand_end","status":standing["status"],"t_s":float(sim.data.time)})
            if standing["status"] == "passed":
                activation = snapshot(sim)
                events.append({"phase":"GRU_start","t_s":float(sim.data.time)})
                walking = trial(stand,stand_quat,out/"walking.csv","wait-mean",BLEND_S,False,
                    simulation=sim,neutral_target=neutral,viewer_context=nullcontext(viewer),
                    before_physics=lambda elapsed:support.restore_during(elapsed,BLEND_S),
                    reactivation_s=.1,history_mode="applied",phase_mode="restart",reactivation_curve="linear")
                events.extend({"phase":e["to"],"reason":e["reason"],"t_s":e["t_s"]} for e in walking["transitions"])
                events.append({"phase":"GRU_end","status":walking["status"],"t_s":float(sim.data.time)})
    boundary = bool(walking and np.isclose(walking["activation_time_s"],standing["final"]["t_s"])
        and np.array_equal(walking["first_activation"]["q_before_rad"],standing["final"]["q_rad"])
        and np.array_equal(walking["first_activation"]["applied_target_rad"],standing["final"]["target_rad"]))
    directions = sum(m["direction_observed"] is True for m in walking["maneuvers"]) if walking else 0
    waits = sum(m["zero_settled"] is True for m in walking["maneuvers"]) if walking else 0
    passed = bool(boundary and support.restored() and directions==7 and waits==8 and
        walking["completed_without_nonfoot_contact"] and np.isclose(sim.data.time,53.4))
    return {"scope":"simulation_development_only","capture_sha256":capture_sha256,
        "lying_samples":count,"lying_q_measured_rad":raw_q.tolist(),
        "lying_q_sim_rad":start_q.tolist(),"clipped_deg":np.degrees(start_q-raw_q).tolist(),
        "standing_reference_rad":stand.tolist(),"wait_target_rad":neutral.tolist(),
        "standing_reference_source":"last five seconds measured with Sport; not its commanded trajectory",
        "initial_height_method":"lowest foot sole at floor, followed by physical settling; height absent from capture",
        "rise_duration_s":RISE_S,"support_factor_sim_only":STIFFNESS_FACTOR,
        "lift":lifted,"fixstand":standing,"activation":activation,"walking":walking,"events":events,
        "physics_time_s":float(sim.data.time),"physics_resets_after_crouch_initialization":0,
        "continuous_boundary_verified":boundary,"original_p0_restored":support.restored(),
        "directions":directions,"waits":waits,"continuous_pass":passed}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--calibration",type=Path)
    parser.add_argument("--initial",type=Path)
    parser.add_argument("--reference",type=Path,default=Path(__file__).resolve().parent/"model/posturas-referencia.json")
    parser.add_argument("--capture",type=int,choices=(1,2),default=2)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--view",action="store_true")
    args=parser.parse_args()
    if (args.calibration is None) != (args.initial is None):
        parser.error("Provide both capture CSVs, or use the bundled reference")
    args.out.mkdir(parents=True,exist_ok=False)
    if args.calibration is not None:
        q,ori,_=read_capture(args.calibration)
        neutral=mean_neutral_target(q,ori,BLEND_S)
        result=run(args.initial,neutral,args.out,args.view)
    else:
        data=json.loads(args.reference.read_text())
        if data.get("schema_version") != 1:
            raise ValueError("Unsupported reference format")
        ref=data["captures"][args.capture-1]
        def vector(name,size):
            value=np.asarray(ref[name],dtype=float)
            if value.shape!=(size,) or not np.isfinite(value).all():
                raise ValueError(f"Invalid reference {name}")
            return value
        result=run_reference(vector("lying_q_measured_rad",12),vector("lying_quat_wxyz",4),
            ref["lying_samples"],vector("standing_reference_rad",12),vector("standing_quat_wxyz",4),
            ref["capture_sha256"],vector("wait_target_rad",12),args.out,args.view)
        result["reference_source"]="bundled derived reference, without raw capture"
    file=args.out/"summary.json"
    file.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"continuous_pass":result["continuous_pass"],"rise":result["lift"]["status"],
        "fixstand":result["fixstand"]["status"] if result["fixstand"] else None,
        "directions":result["directions"],"waits":result["waits"],"seconds":result["physics_time_s"],
        "summary":str(file)}))
    return 0 if result["continuous_pass"] else 1


if __name__=="__main__":
    raise SystemExit(main())
