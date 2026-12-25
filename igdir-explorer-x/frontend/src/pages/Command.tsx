import { useMemo } from "react";
import { REST, RoverRig } from "@/three/rover/rig";
import { Studio } from "@/three/Studio";

export default function Command() {
  const rig = useMemo(() => new RoverRig({ pickable: true }), []);
  (window as unknown as Record<string, unknown>).rig = rig;
  (window as unknown as Record<string, unknown>).REST = REST;
  return (
    <div className="h-full">
      <Studio>
        <primitive object={rig.root} />
      </Studio>
    </div>
  );
}
