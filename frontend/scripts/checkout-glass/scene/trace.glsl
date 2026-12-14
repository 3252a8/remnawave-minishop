// One path through the object for every pixel and frame. Each path carries one
// wavelength with an index of refraction of its own: that is where the rainbows
// come from. The sums of all frames are kept in a float texture.

uint seed;
float random() {
  seed = seed * 747796405u + 2891336453u;
  uint w = ((seed >> ((seed >> 28u) + 4u)) ^ seed) * 277803737u;
  return float((w >> 22u) ^ w) / 4294967295.;
}

float nearest(vec3 p) {
  vec3 m = object(p);
  return min(m.x, m.y);
}

const vec2 E = vec2(.0015, 0);

vec3 normalAt(vec3 p) {
  return normalize(vec3(
    nearest(p + E.xyy) - nearest(p - E.xyy),
    nearest(p + E.yxy) - nearest(p - E.yxy),
    nearest(p + E.yyx) - nearest(p - E.yyx)
  ));
}

vec3 glassNormalAt(vec3 p) {
  return normalize(vec3(
    object(p + E.xyy).x - object(p - E.xyy).x,
    object(p + E.yxy).x - object(p - E.yxy).x,
    object(p + E.yyx).x - object(p - E.yyx).x
  ));
}

mat3 turnX(float a) { float c = cos(a), n = sin(a); return mat3(1, 0, 0, 0, c, n, 0, -n, c); }
mat3 turnY(float a) { float c = cos(a), n = sin(a); return mat3(c, 0, -n, 0, 1, 0, n, 0, c); }
mat3 turnZ(float a) { float c = cos(a), n = sin(a); return mat3(c, n, 0, -n, c, 0, 0, 0, 1); }

/// The colour of a wavelength, 0 red to 1 violet; all of them together are white.
vec3 spectrum(float t) {
  vec3 c = vec3(
    exp(-pow((t - .16) / .17, 2.)) + .28 * exp(-pow((t - .97) / .09, 2.)),
    exp(-pow((t - .46) / .17, 2.)),
    exp(-pow((t - .78) / .17, 2.))
  );
  return c / vec3(.3116, .3012, .2800);
}

vec3 scattered(vec3 n) {
  float a = TAU * random(), z = random() * 2. - 1.;
  return normalize(n + vec3(sqrt(1. - z * z) * vec2(cos(a), sin(a)), z) * .999);
}

vec3 brushed(vec3 rd, vec3 n, float rough) {
  vec3 d = normalize(reflect(rd, n) + scattered(n) * rough);
  return dot(d, n) < 0. ? reflect(d, n) : d;
}

vec3 matt(float id) {
  if (id == PAINT) return tint * .85 + .05;
  if (id == GLOW) return tint;
  return DAY ? vec3(.90, .92, .92) : vec3(.62, .62, .68);
}

/// The front element of a camera: rings, coating and two small reflections.
vec3 lensColor(vec2 at) {
  float l = length(at);
  vec3 c = vec3(.0035, .0035, .0045);
  c += vec3(.016, .016, .02) * smoothstep(.0035, 0., abs(l - .084));
  c += vec3(.012, .012, .018) * smoothstep(.02, 0., abs(l - .062));
  c *= 1. - .75 * smoothstep(.054, .050, l);
  c += vec3(.022, .022, .034) * smoothstep(.0025, 0., abs(l - .0505));
  c += vec3(.010, .012, .040) * smoothstep(.046, .016, l);
  c += vec3(.030, .034, .060) * smoothstep(.002, 0., abs(l - .027));
  c = mix(c, vec3(.002), smoothstep(.0165, .0145, l));
  c += vec3(.55, .62, 1) * .55 * smoothstep(.011, .002, length((at - vec2(.014, .016)) * vec2(1, 1.5)));
  c += vec3(.62, .35, 1) * .16 * smoothstep(.013, .002, length(at - vec2(-.017, -.015)));
  c += vec3(.2, .55, .9) * .05 * smoothstep(.02, 0., length(at - vec2(.028, -.022)));
  return c;
}

/// A ray meets a phone. Returns false where the path ends: at the lit screen.
bool phoneSurface(float id, vec3 p, vec3 n, inout vec3 rd, inout vec3 through, inout vec3 light) {
  vec3 q = phoneAt(id == PHONE_FRONT || id == PHONE_BUTTON ? 0 : 1, p);
  bool body = id == PHONE_FRONT || id == PHONE_BACK;
  bool face = body && phoneOutline(q.xy) < -.011 && abs(q.z) > .036;
  vec3 metal = DAY ? vec3(.86, .85, .83) : vec3(.40, .48, .66);

  if (id == PHONE_FRONT && face && q.z > 0.) {
    vec2 uv = vec2(q.x / .924 + .5, .5 - q.y / 1.95);
    light += through * pow(textureLod(phoneScreen, uv, 0.).rgb, vec3(2.2)) * (DAY ? 1.05 : 1.7);
    return false;
  }
  if (id == LENS_RING || id == PHONE_BUTTON || (body && !face)) {
    bool antenna = body && abs(abs(q.y) - .79) < .0075 && abs(q.x) > .40;
    through *= antenna ? metal * .42 : metal;
    rd = antenna ? scattered(n) : brushed(rd, n, id == LENS_RING ? .05 : .16);
  } else if (id == LENS_GLASS) {
    vec2 at = vec2(FAR);
    for (int i = 0; i < 3; i++) {
      vec2 from = q.xy - lensAt(i);
      if (length(from) < length(at)) at = from;
    }
    vec3 c = lensColor(at);
    light += through * c * (DAY ? .35 : .5);
    through *= c + .004;
    rd = scattered(n);
  } else if (id == FLASH) {
    float l = length(q.xy - FLASH_AT);
    vec3 c = mix(vec3(.92, .84, .58), vec3(.60, .61, .62), smoothstep(.006, .022, l));
    through *= c * (1. - .45 * smoothstep(.004, 0., abs(l - .025)));
    light += through * .04;
    rd = scattered(n);
  } else if (id == SENSOR) {
    through *= .006;
    rd = scattered(n);
  } else if (random() < .2) {
    through *= DAY ? vec3(.8) : vec3(.30, .36, .52);
    rd = brushed(rd, n, .38);
  } else {
    through *= DAY
      ? vec3(.80, .80, .79) * mix(.62, 1.04, smoothstep(-1.05, .5, q.y))
      : vec3(.115, .15, .255) * mix(.16, .86, smoothstep(-1.05, .62, q.y - .35 * q.x));
    rd = scattered(n);
  }
  return true;
}

float polish(float id) {
  if (id == LENS_GLASS) return DAY ? .035 : .016;
  if (id == PHONE_BACK) return 0.;
  return id == PHONE_FRONT ? .012 : .05;
}

float innerGlow() {
  if (DAY) return .06;
  return filled ? .34 : 1.25;
}

void main() {
  vec2 pixel = gl_FragCoord.xy + corner;
  seed = uint(pixel.x) * 1973u + uint(pixel.y) * 9277u + uint(frame) * 26699u | 1u;
  random();
  random();

  vec2 uv = (pixel + vec2(random(), random()) - .5 * full) / full * 2.;
  mat3 view = transpose(turnX(turn.x) * turnY(turn.y) * turnZ(turn.z));
  mat3 world = transpose(view);
  float camera = PHONES ? 13. : 5.2;
  vec3 ro = view * vec3(0, 0, camera), rd = view * normalize(vec3(uv * zoom, -camera));
  if (PHONES) ro += rd * 9.;

  float wave = random();
  vec3 through = spectrum(wave), light = vec3(0);
  float index = 1.47 + dispersion * (pow(wave, 1.25) - .4);
  bool inside = false;
  float cover = 0.;

  for (int bounce = 0; bounce < 16; bounce++) {
    float d = 0.;
    bool hit = false;
    vec3 p;
    for (int i = 0; i < 170 && d < 9.; i++) {
      p = ro + rd * d;
      vec3 q = object(p);
      float near = min(inside ? -q.x : q.x, q.y);
      if (near < .0004) {
        hit = true;
        break;
      }
      d += near * .92;
    }
    if (!hit) {
      if (bounce > 0) light += through * surroundings(world * rd);
      break;
    }
    cover = 1.;
    vec3 q = object(p);
    if (inside) through *= exp(-d * density * (vec3(1) - tint * .75));

    if (q.y < .0012 && q.y <= abs(q.x) + .0006) {
      vec3 n = normalAt(p);
      if (dot(n, rd) > 0.) n = -n;
      if (random() < polish(q.z) + .95 * pow(1. - max(0., dot(n, -rd)), 5.)) {
        rd = reflect(rd, n);
      } else if (PHONES) {
        if (!phoneSurface(q.z, p, n, rd, through, light)) break;
      } else {
        if (q.z == GLOW) light += through * tint * innerGlow();
        through *= matt(q.z);
        rd = scattered(n);
      }
      ro = p + n * .003;
      inside = object(ro).x < 0.;
    } else {
      vec3 n = glassNormalAt(p);
      if (inside) n = -n;
      float ratio = inside ? index : 1. / index;
      float c = clamp(dot(n, -rd), 0., 1.);
      float straight = pow((index - 1.) / (index + 1.), 2.);
      float bent = ratio * ratio * (1. - c * c);
      float slope = inside && bent < 1. ? sqrt(1. - bent) : c;
      float mirrored = bent >= 1. ? 1. : straight + (1. - straight) * pow(1. - slope, 5.);
      if (random() < mirrored) {
        rd = reflect(rd, n);
        ro = p + n * .0025;
      } else {
        rd = normalize(refract(rd, n, ratio));
        ro = p - n * .0025;
        inside = !inside;
      }
    }

    float left = max(through.r, max(through.g, through.b));
    if (left < .004) break;
    if (bounce > 5) {
      if (random() > min(1., left)) break;
      through /= min(1., left);
    }
  }

  vec4 path = vec4(clamp(light, 0., 14.), cover);
  color = frame < .5 ? path : path + texelFetch(sums, ivec2(gl_FragCoord.xy), 0);
}
