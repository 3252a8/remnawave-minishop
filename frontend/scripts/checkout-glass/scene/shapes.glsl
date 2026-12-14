// Every object as two distances: to its glass (x) and to what is solid inside or
// on it (y), with the id of the solid's material (z).

const float FAR = 9.;
const float TAU = 6.2831853;

const float PAINT = 1.;  // matt, in the object's own colour
const float GLOW = 6.;   // the same colour, lit from inside
const float LABEL = 8.;  // a light stroke on a dark body
const float PHONE_FRONT = 10.;
const float PHONE_BACK = 11.;
const float PHONE_BUTTON = 13.;
const float LENS_GLASS = 15.;
const float LENS_RING = 16.;
const float FLASH = 17.;
const float SENSOR = 18.;

float extrude(float d, float z, float halfHeight, float round_) {
  vec2 w = vec2(d + round_, abs(z) - halfHeight + round_);
  return min(max(w.x, w.y), 0.) + length(max(w, 0.)) - round_;
}

float roundBox(vec3 p, vec3 size, float round_) {
  vec3 q = abs(p) - size + round_;
  return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - round_;
}

float roundRect(vec2 p, vec2 size, float round_) {
  vec2 q = abs(p) - size + round_;
  return length(max(q, 0.)) + min(max(q.x, q.y), 0.) - round_;
}

float ring(vec3 p, float radius, float width) {
  return length(vec2(length(p.xy) - radius, p.z)) - width;
}

float rod(vec3 p, vec3 a, vec3 b, float width) {
  vec3 pa = p - a, ba = b - a;
  return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0., 1.)) - width;
}

float smoothMin(float a, float b, float k) {
  float h = max(k - abs(a - b), 0.) / k;
  return min(a, b) - h * h * k * .25;
}

/// A flat drawing: its distance field is a texture.
float drawing(sampler2D field, vec2 p) {
  vec2 uv = p / drawingScale * .5 + .5;
  vec2 inside = clamp(uv, .002, .998);
  float outside = length(uv - inside) * 2.;
  return (textureLod(field, inside, 0.).r + outside) * drawingScale;
}

vec3 plate(vec3 p) {
  return vec3(extrude(drawing(outline, p.xy), p.z, halfDepth, bevel), FAR, 0.);
}

/// A clear drawing with a part of it filled: levels of a signal.
vec3 filledPlate(vec3 p) {
  float glass = extrude(drawing(outline, p.xy), p.z, halfDepth, bevel);
  float fill = extrude(drawing(filling, p.xy) + .075, p.z, halfDepth * .5, .04);
  return vec3(glass, fill, GLOW);
}

/// `param` is the share of the ring that is filled; below zero there is nothing in it.
vec3 filledRing(vec3 p) {
  float glass = extrude(abs(length(p.xy) - .72) - .2, p.z, halfDepth, bevel);
  if (param < 0.) return vec3(glass, FAR, GLOW);
  float angle = atan(p.x, p.y);
  if (angle < 0.) angle += TAU;
  float end = param * TAU;
  float nearest = clamp(angle, 0., end);
  if (angle > end && TAU - angle < angle - end) nearest = 0.;
  vec2 middle = vec2(sin(nearest), cos(nearest)) * .72;
  return vec3(glass, length(vec3(p.xy - middle, p.z)) - .055, GLOW);
}

vec3 coin(vec3 p) {
  float radius = length(p.xy);
  float body = extrude(radius - .9, p.z, halfDepth, bevel);
  float hollow = extrude(radius - .72, abs(p.z) - halfDepth, .05, .03);
  float sign_ = extrude(drawing(outline, p.xy), p.z, halfDepth * .42, .02);
  return vec3(max(body, -hollow), sign_, GLOW);
}

vec3 giftBox(vec3 p) {
  vec3 low = p + vec3(0, .12, 0), wrap = p - vec3(0, .04, 0);
  float box = max(roundBox(low, vec3(.72, .55, .72), .05), -roundBox(low, vec3(.62, .45, .62), .03));
  box = min(box, roundBox(p - vec3(0, .52, 0), vec3(.8, .13, .8), .05));

  float ribbon = min(
    roundBox(wrap, vec3(.13, .63, .83), .02),
    roundBox(wrap, vec3(.83, .63, .13), .02)
  );
  ribbon = max(ribbon, -roundBox(p - vec3(0, .02, 0), vec3(.815, .635, .815), .02));

  vec3 loop = p - vec3(0, .83, 0);
  loop.x = abs(loop.x);
  loop.xy -= vec2(.27, .04);
  loop.xy = mat2(cos(.5), -sin(.5), sin(.5), cos(.5)) * loop.xy;
  float bow = max(
    abs(length(vec2(loop.x * .72, loop.y * 1.25)) - .2) - .025,
    abs(loop.z) - .11
  );
  float knot = roundBox(p - vec3(0, .76, 0), vec3(.1, .09, .12), .05);
  return vec3(box, min(ribbon, min(bow * .7, knot)), PAINT);
}

vec3 crystal(vec3 p) {
  vec3 q = abs(p);
  float slope = dot(q, normalize(vec3(1., .62, 1.)));
  float glass = max(max(slope - .62, p.y - .62), dot(q.xz, vec2(.7071)) - .72);
  return vec3(glass * .95, (slope - .2) * .9, GLOW);
}

vec3 planet(vec3 p) {
  vec3 q = p;
  q.xy = mat2(.94, -.34, .34, .94) * q.xy;
  return vec3(length(p) - .56, extrude(abs(length(q.xz) - .86) - .13, q.y, .03, .02), PAINT);
}

vec3 cube(vec3 p) {
  float glass = max(roundBox(p, vec3(.62), .07), .44 - length(p));
  return vec3(glass, length(p) - .3, GLOW);
}

vec3 prism(vec3 p) {
  vec2 q = p.xy + vec2(0, .12);
  float side = max(max(dot(q, vec2(.866, .5)), dot(q, vec2(-.866, .5))), -q.y) - .46;
  return vec3(extrude(side, p.z, .62, .03), FAR, 0.);
}

vec3 tunnel(vec3 p) {
  float glass = FAR;
  for (int i = 0; i < 5; i++) {
    float k = float(i);
    float across = length(p.xy - vec2(.07, .03) * k) - (.82 - .14 * k);
    float along = max(abs(p.z + .3 * k - .45) - .07, 0.);
    glass = min(glass, length(vec2(across, along)) - .045);
  }
  return vec3(glass, length(p - vec3(.28, .12, -.75)) - .13, GLOW);
}

vec3 globe(vec3 p) {
  float lines = ring(p.xzy, .74, .013);
  for (int i = 0; i < 3; i++) {
    float a = float(i) * 1.0472;
    vec3 q = vec3(cos(a) * p.x + sin(a) * p.z, p.y, -sin(a) * p.x + cos(a) * p.z);
    lines = min(lines, ring(q, .74, .013));
  }
  for (int i = 0; i < 2; i++) {
    float y = i == 0 ? .4 : -.4;
    lines = min(lines, ring((p - vec3(0, y, 0)).xzy, .623, .013));
  }
  return vec3(length(p) - .8, min(lines, length(p - vec3(.33, .28, .6)) - .06), GLOW);
}

vec3 server(vec3 p) {
  vec3 near = vec3(FAR, FAR, 3.);
  for (int i = 0; i < 3; i++) {
    vec3 q = p - vec3(0, .5 - .5 * float(i), 0);
    near.x = min(near.x, roundBox(q, vec3(.78, .2, .5), .06));
    float lamp = roundBox(q - vec3(-.5, 0, .3), vec3(.12, .05, .03), .02);
    if (lamp < near.y) near.yz = vec2(lamp, GLOW);
    float slot = roundBox(q - vec3(.2, 0, .3), vec3(.36, .022, .03), .015);
    if (slot < near.y) near.yz = vec2(slot, LABEL);
  }
  return near;
}

vec3 nodes(vec3 p) {
  vec3 at[6] = vec3[6](
    vec3(0), vec3(.72, .42, .1), vec3(-.66, .5, -.15),
    vec3(-.5, -.62, .2), vec3(.5, -.6, -.2), vec3(.02, .86, .25)
  );
  float glass = FAR, links = length(p) - .13;
  for (int i = 0; i < 6; i++) {
    glass = min(glass, length(p - at[i]) - (i == 0 ? .32 : .19));
    if (i > 0) links = min(links, rod(p, at[0], at[i], .026));
  }
  links = min(links, rod(p, at[1], at[5], .016));
  links = min(links, rod(p, at[2], at[3], .016));
  links = min(links, rod(p, at[3], at[4], .016));
  return vec3(glass, links, GLOW);
}

vec3 atom(vec3 p) {
  float glass = length(p) - .3;
  for (int i = 0; i < 3; i++) {
    float a = float(i) * 1.0472;
    vec2 u = mat2(cos(a), sin(a), -sin(a), cos(a)) * p.xy;
    vec3 q = vec3(u.x, u.y * .94 + p.z * .34, -u.y * .34 + p.z * .94);
    float path = length(vec2(q.x, q.y * 2.35)) - .88;
    glass = min(glass, length(vec2(path * .55, q.z)) - .045);
  }
  return vec3(glass, length(p) - .16, GLOW);
}

vec3 hourglass(vec3 p) {
  float y = abs(p.y), radius = length(p.xz);
  float wall = radius - (.1 + .46 * smoothstep(.02, .62, y));
  float glass = min(max(wall * .8, y - .72), max(radius - .6, abs(y - .79) - .07));
  float level = p.y < 0. ? p.y + .34 - .22 * (1. - radius * 1.6) : p.y - .3;
  float sand = max(max((wall + .07) * .8, level), -p.y - .69);
  return vec3(glass, min(sand, max(radius - .018, y - .5)), GLOW);
}

// Two phones: the lit screen of one and the back of the other. `param` is how far
// the second has moved out from behind the first.

vec3 phoneAt(int n, vec3 p) {
  if (n == 0) return p - vec3(.31, -.1, .26);
  vec3 q = p - mix(vec3(.22, -.04, -.12), vec3(-.29, .12, -.16), param);
  q.xz = -q.xz;
  return q;
}

vec2 lensAt(int i) {
  return i == 0 ? vec2(.283, .797) : i == 1 ? vec2(.283, .553) : vec2(.062, .675);
}

const vec2 FLASH_AT = vec2(.055, .872);
const vec2 SENSOR_AT = vec2(.055, .478);

float phoneOutline(vec2 p) {
  return roundRect(p, vec2(.462, .975), .155);
}

float sideButton(vec3 q, float y, float halfLength) {
  return length(vec2(max(abs(q.y - y) - halfLength, 0.), q.z)) - .0165;
}

vec3 phones(vec3 p) {
  vec2 near = vec2(FAR, 0.);
  for (int n = 0; n < 2; n++) {
    vec3 q = phoneAt(n, p);
    float body = extrude(phoneOutline(q.xy), q.z, .05, .011);
    if (n == 1) {
      float island = roundRect(q.xy - vec2(.172, .675), vec2(.252, .258), .12);
      body = smoothMin(body, extrude(island, q.z + .05, .018, .012), .022);
    }
    if (body < near.x) near = vec2(body, n == 0 ? PHONE_FRONT : PHONE_BACK);

    // Buttons are on the side turned to us.
    float edge = n == 0 ? q.x + .462 : q.x - .462;
    float button = n == 0
      ? min(min(sideButton(q, .30, .085), sideButton(q, .06, .085)), sideButton(q, .52, .035))
      : min(sideButton(q, .34, .13), sideButton(q, -.36, .11));
    button = extrude(max(button, abs(edge) - .009), edge, .0085, .004);
    if (button < near.x) near = vec2(button, PHONE_BUTTON);
    if (n == 0) continue;

    for (int i = 0; i < 3; i++) {
      float r = length(q.xy - lensAt(i));
      float rim = max(
        extrude(r - .113, q.z + .083, .022, .007),
        -extrude(r - .097, q.z + .108, .012, .002)
      );
      if (rim < near.x) near = vec2(rim, LENS_RING);
      float glass = extrude(r - .0965, q.z + .092, .01, .003);
      if (glass < near.x) near = vec2(glass, LENS_GLASS);
    }
    float flash = extrude(length(q.xy - FLASH_AT) - .037, q.z + .067, .006, .004);
    if (flash < near.x) near = vec2(flash, FLASH);
    float sensor = extrude(length(q.xy - SENSOR_AT) - .034, q.z + .067, .004, .002);
    if (sensor < near.x) near = vec2(sensor, SENSOR);
  }
  return vec3(FAR, near);
}
