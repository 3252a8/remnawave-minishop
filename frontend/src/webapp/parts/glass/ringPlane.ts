/**
 * Where the filling of a ring lies in its picture. The clip of a ring shows it empty
 * and full, turning slowly; the end of its filling is put between the two while it
 * is drawn, so it goes to any share in one smooth move.
 */

import type { GlassCamera } from "$lib/appearance/art/glass.js";

const DISTANCE = 5.2;
/** How deep in the glass the filling seems to lie: nearer than it is, as all things in glass. */
const DEPTH = 0.09;

/**
 * A matrix from the square of the picture (0 to 1, from its left top corner) to the
 * plane of the ring, by columns: x and y there are the first two over the third.
 */
export function ringPlane(
  { tilt, yaw, turn, zoom }: GlassCamera,
  [left, top, side]: readonly number[],
  place: number
): Float32Array {
  const y = yaw + turn * (place - 0.5);
  const [sx, cx, sy, cy] = [Math.sin(tilt), Math.cos(tilt), Math.sin(y), Math.cos(y)];
  // The axes of the camera as the object sees them.
  const right = [cy, 0, sy];
  const up = [sx * sy, cx, -sx * cy];
  const back = [-cx * sy, sx, cx * cy];
  const eye = back.map((part) => part * DISTANCE);

  const across = right.map((part) => part * 2 * side * zoom);
  const down = up.map((part) => part * -2 * side * zoom);
  const corner = eye.map(
    (part, i) => -part + (right[i] * (2 * left - 1) + up[i] * (1 - 2 * top)) * zoom
  );
  const rise = DEPTH - eye[2];
  return new Float32Array(
    [across, down, corner].flatMap((ray) => [
      eye[0] * ray[2] + ray[0] * rise,
      eye[1] * ray[2] + ray[1] * rise,
      ray[2],
    ])
  );
}

/**
 * How much of the filling a place of the picture shows: `plane` and `level` are given
 * from outside, `at` is the place. The sizes are those of the ring in the scene.
 */
export const RING_FILLING = `
uniform mat3 plane;
uniform float level;
float filling(vec2 at) {
  vec3 far = plane * vec3(at, 1.);
  vec2 p = far.xy / far.z;
  float radius = length(p), angle = atan(p.x, p.y);
  if (angle < 0.) angle += 6.2831853;
  float side = min(1., abs(radius - .72) / .16);
  float cap = .07 * (1. - side * side * side * side);
  float before = (level * 6.2831853 - angle) * .72 + cap;
  float behind = (angle - 6.2831853) * .72 + cap;
  return smoothstep(-.0075, .0075, max(before, behind));
}`;
