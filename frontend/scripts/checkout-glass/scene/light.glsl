// What the glass reflects and refracts: lamps in a dark room, or a bright studio
// with black flags that give clear glass its edges.

/// A soft rectangle of light seen in the direction `d`.
float panel(vec3 d, vec3 at, vec3 up, float halfWidth, float halfHeight, float soft) {
  vec3 n = normalize(at), u = normalize(up);
  float k = dot(d, n);
  if (k <= 0.) return 0.;
  vec3 q = d / k;
  vec2 a = abs(vec2(dot(q, cross(n, u)), dot(q, u)));
  return smoothstep(halfWidth + soft, halfWidth, a.x)
    * smoothstep(halfHeight + soft, halfHeight, a.y);
}

const vec3 UP = vec3(0, 1, 0);
const vec3 ASIDE = vec3(1, 0, 0);
const vec3 SLANT = vec3(.6, 1, 0);

vec3 phoneStudio(vec3 d) {
  vec3 c = mix(vec3(.13, .15, .17), vec3(.62, .65, .68), smoothstep(-.8, .9, d.y));
  c += 3. * panel(d, vec3(-.7, .75, .35), UP, .2, 1., .4);
  c += 1.4 * panel(d, vec3(-1, 0, .12), UP, .05, 1.6, .05);
  c *= 1. - .8 * panel(d, vec3(-.8, -.1, -.3), UP, .2, 1.4, .1);
  return c;
}

vec3 phoneNight(vec3 d) {
  vec3 c = vec3(.012);
  c += vec3(2.3, 2.2, 2.1) * panel(d, vec3(-.95, .35, .55), UP, .22, 1.1, .5);
  c += 1.5 * panel(d, vec3(-.35, .9, .6), ASIDE, .3, 1.2, .7);
  c += vec3(.95, .93, .9) * panel(d, vec3(-.94, .5, -.33), UP, .3, .8, .9);
  c += 2.6 * panel(d, vec3(-1, 0, .05), UP, .04, 1.7, .04);
  c += vec3(1.2, 1.25, 1.4) * panel(d, vec3(1, .2, .35), UP, .1, 1.2, .2);
  c += .5 * panel(d, vec3(.1, -.2, 1), UP, .5, .8, .8);
  return c;
}

vec3 studio(vec3 d) {
  vec3 c = mix(vec3(.16, .21, .26), vec3(.62, .70, .75), smoothstep(-.7, .9, d.y));
  if (d.z < -.5) {
    vec2 q = d.xy / -d.z;
    c = mix(c, vec3(.36, .45, .51) + .16 * (q.y - q.x * .5), smoothstep(1.1, .45, length(q)));
  }
  c += 4.2 * panel(d, vec3(-.7, .9, .5), vec3(1, .8, 0), .12, 1.3, .04);
  c += 3.2 * panel(d, vec3(1, .15, .35), UP, .08, 1.3, .03);
  c += 2.6 * panel(d, vec3(.78, .2, -1), SLANT, .05, 1.8, .02);
  c += 2.2 * panel(d, vec3(-.95, -.4, -1), SLANT, .06, 1.6, .03);
  c *= 1. - .96 * panel(d, vec3(-1, -.1, .1), vec3(.2, 1, 0), .24, 1.4, .04);
  c *= 1. - .95 * panel(d, vec3(.35, -1, .2), ASIDE, .24, 1.4, .05);
  c *= 1. - .93 * panel(d, vec3(1.2, -.2, -1), SLANT, .15, 1.8, .04);
  c *= 1. - .93 * panel(d, vec3(-.95, .35, -1), SLANT, .13, 1.6, .04);
  c *= 1. - .9 * panel(d, vec3(.1, 1, -.3), ASIDE, .14, 1.4, .04);
  return c;
}

vec3 night(vec3 d) {
  vec3 c = vec3(.006, .005, .012);
  c += 6.5 * panel(d, vec3(-.8, .75, .45), vec3(1, 1, 0), .1, 1.5, .03);
  c += 4.5 * panel(d, vec3(.95, .2, .35), vec3(-.25, 1, 0), .07, 1.2, .03);
  c += tint * 3.5 * panel(d, vec3(.35, -.9, .35), vec3(1, .3, 0), .16, 1.2, .3);
  c += 1.8 * panel(d, vec3(.75, .15, -1), SLANT, .05, 1.8, .02);
  c += tint * 1.6 * panel(d, vec3(1.15, .1, -1), vec3(.75, 1, 0), .12, 1.8, .2);
  c += 2.4 * panel(d, vec3(-.95, -.35, -1), SLANT, .07, 1.6, .03);
  if (d.z < -.5) {
    vec2 q = d.xy / -d.z;
    float below = smoothstep(.05, -.42, q.x * .55 + q.y);
    float streak = smoothstep(.05, 0., abs(q.x * .8 - q.y * .6 - .17) - .012);
    c += tint * (.035 + 1.5 * below * below) * smoothstep(1.1, .5, length(q));
    c += mix(tint, vec3(1), .35) * .5 * streak * smoothstep(.9, .1, length(q));
  }
  return c;
}

vec3 surroundings(vec3 d) {
  if (PHONES) return DAY ? phoneStudio(d) : phoneNight(d);
  return DAY ? studio(d) : night(d);
}
