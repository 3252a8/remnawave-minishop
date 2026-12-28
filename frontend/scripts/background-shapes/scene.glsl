#version 300 es
// The forms of the background `shapes`, path traced in grey (generate.mjs adds up the
// samples): a satin plastic under studio lights. Red is the light, alpha the outline.
precision highp float;
precision highp sampler2D;

uniform sampler2D prev;  // the sum of the samples so far
uniform float frame;
uniform vec2 res;
uniform int shape;  // 0 spheres, 1 rings, 2 ribbons
uniform int light;  // 1: the lights of the light scheme
out vec4 color;

const float TAU = 6.2831853;

// ---- Random numbers (PCG) ----

uint seed;

float rnd() {
  seed = seed * 747796405u + 2891336453u;
  uint word = ((seed >> ((seed >> 28u) + 4u)) ^ seed) * 277803737u;
  return float((word >> 22u) ^ word) / 4294967295.0;
}

/** A direction around the normal, more often close to it. */
vec3 cosine(vec3 n) {
  float a = TAU * rnd();
  float z = 2.0 * rnd() - 1.0;
  float r = sqrt(max(0.0, 1.0 - z * z));
  return normalize(n + vec3(r * cos(a), r * sin(a), z));
}

// ---- The forms, as distances ----

mat2 turn(float a) {
  float c = cos(a);
  float s = sin(a);
  return mat2(c, s, -s, c);
}

float torus(vec3 p, float radius, float width) {
  return length(vec2(length(p.xy) - radius, p.z)) - width;
}

float spheres(vec3 p) {
  float large = length(p - vec3(0.30, 0.22, -0.1)) - 0.92;
  float small = length(p - vec3(-0.50, -0.62, 0.62)) - 0.44;
  return min(large, small);
}

float rings(vec3 p) {
  vec3 q = p - vec3(0.30, 0.30, 0.0);
  q.yz *= turn(0.70);
  q.xz *= turn(-0.42);
  vec3 u = p - vec3(-0.22, -0.42, 0.12);
  u.xz *= turn(1.02);
  u.yz *= turn(0.55);
  return min(torus(q, 0.68, 0.215), torus(u, 0.68, 0.215));
}

/** Nine round rods side by side along a curve that bends and twists. */
float ribbons(vec3 p) {
  const float STEP = 0.165;
  p.xy *= turn(-0.62);
  float x = p.x;
  float curve = 0.34 * sin(x * 1.35 + 0.4) + 0.10 * sin(x * 2.7 + 1.0);
  float slope = 0.459 * cos(x * 1.35 + 0.4) + 0.27 * cos(x * 2.7 + 1.0);
  float across = (p.y - curve) / sqrt(1.0 + slope * slope);
  vec2 q = turn(0.95 * sin(x * 0.95 - 0.5)) * vec2(across, p.z - 0.35 * sin(x * 0.8 + 0.8));
  float nearest = clamp(round(q.x / STEP), -4.0, 4.0);
  float d = 1e9;
  for (float j = -1.0; j <= 1.0; j++) {
    float k = clamp(nearest + j, -4.0, 4.0);
    d = min(d, length(vec2(q.x - k * STEP, q.y + 0.006 * k * k)) - 0.085);
  }
  return d * 0.62;  // the bend and the twist stretch the distance
}

float map(vec3 p) {
  return shape == 0 ? spheres(p) : shape == 1 ? rings(p) : ribbons(p);
}

vec3 normalAt(vec3 p) {
  vec2 e = vec2(0.0012, 0.0);
  return normalize(vec3(
    map(p + e.xyy) - map(p - e.xyy),
    map(p + e.yxy) - map(p - e.yxy),
    map(p + e.yyx) - map(p - e.yyx)
  ));
}

float march(vec3 from, vec3 dir) {
  float t = 0.0;
  for (int i = 0; i < 220; i++) {
    float d = map(from + dir * t);
    if (d < 0.0006) return t;
    t += d;
    if (t > 9.0) break;
  }
  return -1.0;
}

// ---- The studio: a key light, a rim light behind the form, one above ----

/** A soft box: how much of it lies in the direction. */
float softbox(vec3 dir, vec3 to, vec3 up, vec2 size, float soft) {
  vec3 z = normalize(to);
  vec3 u = normalize(cross(up, z));
  vec3 v = cross(z, u);
  float along = dot(dir, z);
  if (along <= 0.0) return 0.0;
  vec2 edge = smoothstep(size + soft, size - soft, abs(vec2(dot(dir, u), dot(dir, v)) / along));
  return edge.x * edge.y;
}

float studio(vec3 dir) {
  const vec3 UP = vec3(0, 1, 0);
  float depth = light == 1 ? 0.65 : 0.22;
  float key = softbox(dir, vec3(-0.80, 0.80, depth), UP, vec2(0.62, 0.48), 0.22);
  float rim = softbox(dir, vec3(0.95, -0.25, -0.55), UP, vec2(0.22, 1.1), 0.10);
  float top = softbox(dir, vec3(0.15, 1.0, -0.35), vec3(1, 0, 0), vec2(0.9, 0.28), 0.2);
  if (light == 1) return 0.30 + 0.16 * dir.y + 2.6 * key + 2.6 * rim + 0.8 * top;
  return 0.012 + 0.02 * max(dir.y, 0.0) + 4.4 * key + 6.4 * rim + 0.9 * top;
}

// ---- One sample ----

void main() {
  seed = uint(gl_FragCoord.x) * 1973u + uint(gl_FragCoord.y) * 9277u + uint(frame) * 26699u + 1u;
  rnd();
  rnd();
  vec2 uv = (gl_FragCoord.xy + vec2(rnd(), rnd()) - 0.5 * res) / res.y * 2.0 * 1.30;
  vec3 at = vec3(0, 0, 6);
  vec3 dir = normalize(vec3(uv, -6.0));
  float t = march(at, dir);
  vec4 value = vec4(0);
  if (t > 0.0) {
    float through = 1.0;
    float lit = 0.0;
    at += dir * t;
    for (int bounce = 0; bounce < 4; bounce++) {
      vec3 n = normalAt(at);
      float mirror = 0.045 + 0.955 * pow(1.0 - max(dot(n, -dir), 0.0), 5.0);
      if (rnd() < mirror) {
        vec3 rough = normalize(n + 0.11 * cosine(n));
        vec3 off = reflect(dir, rough);
        dir = dot(off, n) > 0.0 ? off : reflect(off, n);
      } else {
        dir = cosine(n);
        through *= 0.82;
      }
      at += n * 0.003;
      t = march(at, dir);
      if (t < 0.0) {
        lit += through * studio(dir);
        break;
      }
      at += dir * t;
    }
    value = vec4(vec3(min(lit, 12.0)), 1.0);
  }
  color = texelFetch(prev, ivec2(gl_FragCoord.xy), 0) + value;
}
