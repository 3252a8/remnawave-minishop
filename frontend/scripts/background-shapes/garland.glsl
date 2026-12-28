#version 300 es
// The garland of the effects: a wire with glass bulbs, one tile that repeats sideways
// (generate.mjs adds up the samples). `shape`: 0 the wire with its bulbs, 1 and 2 the light
// of the even and of the odd ones, the glass from inside and its glow.
precision highp float;
precision highp sampler2D;

uniform sampler2D prev;  // the sum of the samples so far
uniform float frame;
uniform vec2 res;
uniform int shape;
out vec4 color;

const float TAU = 6.2831853;
const float BULBS = 6.0;  // one unit apart, as wide as the tile

uint seed;

float rnd() {
  seed = seed * 747796405u + 2891336453u;
  uint word = ((seed >> ((seed >> 28u) + 4u)) ^ seed) * 277803737u;
  return float((word >> 22u) ^ word) / 4294967295.0;
}

mat2 turn(float a) {
  float c = cos(a);
  float s = sin(a);
  return mat2(c, s, -s, c);
}

float numberOf(float i) {
  return mod(i + 60.0, BULBS);
}

vec3 tintOf(float number) {
  if (number < 0.5) return vec3(1.0, 0.16, 0.10);
  if (number < 1.5) return vec3(1.0, 0.62, 0.10);
  if (number < 2.5) return vec3(0.12, 0.85, 0.36);
  if (number < 3.5) return vec3(0.18, 0.50, 1.0);
  if (number < 4.5) return vec3(1.0, 0.26, 0.62);
  return vec3(1.0, 0.86, 0.42);
}

/** The wire hangs between hooks three units apart. */
float wireAt(float x) {
  float t = mod(x, 3.0) / 1.5 - 1.0;
  return 0.52 * t * t - 0.52;
}

/** The place of a bulb: under the wire, a little aslant. */
vec3 toBulb(vec3 p, float i) {
  vec3 q = p - vec3(i + 0.5, wireAt(i + 0.5), 0.0);
  q.xy *= turn(0.16 * sin(numberOf(i) * 2.4 + 0.7));
  return q;
}

float glassOf(vec3 p) {
  vec3 q = p + vec3(0, 0.40, 0);
  float width = 0.165 * (1.0 - 0.42 * smoothstep(-0.02, -0.30, q.y));
  width *= 1.0 - 0.38 * smoothstep(0.05, 0.24, q.y);
  return (length(vec2(length(q.xz) / width, q.y / 0.255)) - 1.0) * 0.125;
}

float socketOf(vec3 p) {
  return max(length(p.xz) - 0.085, abs(p.y + 0.115) - 0.075) - 0.012;
}

/** The distances to the glass and to the wire with the sockets, and the bulb's number. */
vec3 map(vec3 p) {
  float dy = p.y - wireAt(p.x);
  float twist = 0.008 * sin(p.x * 26.0 + atan(p.z, dy) * 2.0);
  float solid = (length(vec2(dy, p.z)) - 0.030 - twist) * 0.70;
  float glass = 1e9;
  float number = 0.0;
  for (float j = -1.0; j <= 1.0; j++) {
    float i = floor(p.x) + j;
    vec3 q = toBulb(p, i);
    float d = glassOf(q);
    if (d < glass) {
      glass = d;
      number = numberOf(i);
    }
    solid = min(solid, socketOf(q));
  }
  return vec3(glass, solid, number);
}

float distanceTo(vec3 p) {
  vec3 m = map(p);
  return min(m.x, m.y);
}

vec3 normalAt(vec3 p) {
  vec2 e = vec2(0.001, 0.0);
  return normalize(vec3(
    distanceTo(p + e.xyy) - distanceTo(p - e.xyy),
    distanceTo(p + e.yxy) - distanceTo(p - e.yxy),
    distanceTo(p + e.yyx) - distanceTo(p - e.yyx)
  ));
}

float softbox(vec3 dir, vec3 to, vec2 size) {
  vec3 z = normalize(to);
  vec3 u = normalize(cross(vec3(0, 1, 0), z));
  float along = dot(dir, z);
  if (along <= 0.0) return 0.0;
  vec2 edge = abs(vec2(dot(dir, u), dot(dir, cross(z, u))) / along);
  edge = smoothstep(size + 0.12, size - 0.12, edge);
  return edge.x * edge.y;
}

float studio(vec3 dir) {
  float key = softbox(dir, vec3(-0.6, 0.9, 0.7), vec2(0.34, 0.42));
  float side = softbox(dir, vec3(0.9, 0.1, 0.3), vec2(0.10, 0.6));
  return 0.16 + 0.12 * dir.y + 3.4 * key + 1.4 * side;
}

/** The lit bulbs of one half: a hot core, the glass around it, a glow that goes out. */
vec4 lit(vec3 p, int half_) {
  vec4 result = vec4(0);
  for (float i = -1.0; i <= BULBS; i++) {
    if (int(mod(i + 60.0, 2.0)) != half_) continue;
    vec3 q = toBulb(vec3(p.xy, 0.0), i);
    float r = length((q.xy + vec2(0, 0.40)) * vec2(1.0, 0.8));
    float inside = smoothstep(0.004, -0.030, glassOf(q));
    float glow = 0.62 * exp(-r * 5.0) * smoothstep(0.78, 0.15, r);
    float white = clamp(exp(-r * r * 120.0) + inside * 0.16, 0.0, 0.94);
    float alpha = max(inside * 0.93, glow);
    if (alpha > result.a) result = vec4(mix(tintOf(numberOf(i)), vec3(1), white) * alpha, alpha);
  }
  return result;
}

vec4 surface(vec3 p, vec3 dir) {
  vec3 m = map(p);
  vec3 n = normalAt(p);
  float mirror = 0.04 + 0.96 * pow(1.0 - max(dot(n, -dir), 0.0), 5.0);
  float a = TAU * rnd();
  float z = 2.0 * rnd() - 1.0;
  vec3 around = normalize(n + vec3(sqrt(1.0 - z * z) * vec2(cos(a), sin(a)), z));
  float shade = studio(around);
  float shine = studio(reflect(dir, n));
  if (m.x < m.y) {
    float depth = 0.45 + 0.55 * pow(max(n.z, 0.0), 1.2);
    float soft = studio(reflect(dir, normalize(n + 0.04 * around)));
    return vec4(tintOf(m.z) * (0.10 + 0.55 * shade * depth) + mirror * shine + 0.105 * soft, 1);
  }
  return vec4(vec3(0.07, 0.19, 0.11) * (0.35 + 1.5 * shade) + mirror * 0.5 * shine, 1);
}

void main() {
  seed = uint(gl_FragCoord.x) * 1973u + uint(gl_FragCoord.y) * 9277u + uint(frame) * 26699u + 1u;
  rnd();
  rnd();
  vec2 at = (gl_FragCoord.xy + vec2(rnd(), rnd())) / res.x * BULBS;
  vec3 p = vec3(at.x, at.y - res.y / res.x * BULBS + 0.10, 3.0);
  const vec3 DIR = vec3(0, 0, -1);
  vec4 value = vec4(0);
  if (shape > 0) {
    value = lit(p, shape - 1);
  } else {
    float t = 0.0;
    for (int i = 0; i < 200 && t < 5.0; i++) {
      float d = distanceTo(p + DIR * t);
      if (d < 0.0008) {
        value = surface(p + DIR * t, DIR);
        break;
      }
      t += d;
    }
  }
  color = texelFetch(prev, ivec2(gl_FragCoord.xy), 0) + value;
}
