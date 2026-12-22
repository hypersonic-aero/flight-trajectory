# Verification and validation

What flight-trajectory has been checked against, and how far it can be trusted.

- **Verification** (cases 1–5): the code solves its equations correctly. Each
  case compares against a closed form, an exact integral of the equations of
  motion, or flow-state, with a stated tolerance. They are pytest tests and
  run in CI; the details are on the page [Verification](verification.md).
- **Validation** (cases 6–8): the model reproduces trajectories published
  by others: computed trajectories (cases 6, 7 and three flights of case 8)
  and the as-flown trajectories of three research flights (case 8). A generic
  vehicle (constant ballistic coefficient, constant $L/D$) is fitted where the
  source gives no parameters, and the result is compared with curves
  digitized from the source's figures. These comparisons
  are run by scripts in the project workspace, not by the package tests; the
  digitized curves are not part of this repository.

## Limits of the model

State these limits whenever you quote a result of this tool:

- **Point mass, 3 degrees of freedom.** No attitude dynamics. The angle of
  attack is a fixed input to the aerodynamic model, and the bank angle is a
  prescribed schedule.
- **Constant or tabulated aerodynamics.** $C_L$ and $C_D$ are constants (or
  come from $B$ and $L/D$), or are interpolated in a table of Mach number and
  angle of attack. There is no aerodynamic database of a real vehicle, and no
  viscous, rarefied or real-gas correction beyond what the table holds.
- **No thrust.** Every trajectory is unpowered. Powered ascent and burn
  phases are not modelled: validation runs start after burnout.
- **No guidance.** No feedback control: the bank schedule is fixed before the
  run, so the tool cannot fly a guided entry or a pull-up law.
- **Spherical Earth.** The Earth is a sphere (WGS 84 constants), rotating or
  not, with inverse-square gravity (no $J_2$) and geometric altitude above the
  sphere; a flat, non-rotating Earth is there for the analytic checks.
  Atmospheres: US76 and CIRA86 through flow-state, an exponential
  atmosphere, and vacuum. There is no wind.
- **Flight data only as published reconstructions.** Most reference curves
  are computed trajectories: Tracy & Wright's and Acton's models, and the
  pre-flight predictions in the HIFiRE-1, HyShot II and HIFLIER papers. Three
  flights (STORT, BOLT-II, BOLT-1B) are compared with their as-flown
  trajectories as the papers plot them: STORT's flown altitude and velocity,
  and the BOLT flights' best estimated trajectories, which are published as
  Mach and Reynolds number only, so their altitude is derived with a model
  atmosphere. None of these sources gives the vehicle's drag: $B$ is fitted,
  and the start state after burnout is read from or fitted to the curves.

## Verification cases

Tolerances are those of the tests (`tests/test_case*.py`). The largest
errors are from the development version; see [Verification](verification.md)
for every check and how it was set up.

| case | what it checks | largest error / tolerance | source |
|---|---|---|---|
| 1 Allen–Eggers | flat Earth, exponential atmosphere, no lift, no gravity: $V(H)$, peak deceleration, and speed and altitude at the peak, against the closed-form ballistic entry (9 entries, $B$ = 100–10 000 kg/m², $\Gamma_E$ = −5 to −60°) | $V(H)/V_\mathrm{ref} - 1$: 1.7e-11 / 1e-7; peak deceleration 2.3e-12 / 1e-7 (relative); altitude of the peak 3.7e-6 m / 1 m | `allen_1958`, pp. 223–224; lecture notes, *Ballistic Trajectories* |
| 2 Equilibrium glide | spherical Earth, US76, constant $L/D$ 2.6 and 4.0: altitude against the equilibrium-glide altitude, and range against the glide-range formula and against its integral with the neglected terms kept | $\lvert H - H_{eq}\rvert$: 175 m / 200 m; range vs formula 2.74 % / 5 %; range vs full integral 0.17 % / 0.5 % | lecture notes, *Lifting and Gliding Trajectories*, eqs. `equilibrium_glide`, `glide_range` |
| 3 Kepler arc | no atmosphere: range angle, apogee and time of flight of 12 arcs, and the 6100 km minimum-energy arc, against the conic solution | range angle 7.8e-13 rad / 1e-9 rad; apogee 3.3e-6 m / 1 mm; time of flight 1.4e-9 s / 1e-6 s; 6100 km range 4.0e-5 m / 1 m | derived from `miele_1989` eqs. (59)–(60) on the Verification page (the textbook reference is missing from the library) |
| 4 Consistency | flat-Earth limit of the spherical model ($R_E = 10^{10}$ m); conservation of energy without drag on the non-rotating and the rotating Earth; integrals of path functions | flat limit: altitude 0.72 m / 10 m, speed 0.036 m/s / 0.1 m/s; energy 1.9e-14 / 1e-9 (relative); path-function integrals 7.1e-9 m / 1e-6 m | `miele_1989` eq. (60a) (energy integral) |
| 5 Free stream | $p$, $T$, $a$, $M$, $\mu$ along a trajectory (0–250 km) against flow-state `solve(altitude, uvel)`; density below 80 km; condition files run through `flow-state run` (7 points) | 0 / 1e-13; density 2.2e-16 / 1e-13; condition files 0 / 1e-14 | flowstate 0.8.0; `noaa_1976` |

Cases 1–3 also ship as the examples `allen-eggers`, `equilibrium-glide` and
`kepler-arc`, and `tests/test_examples.py` checks each against the same
reference.

## Validation cases

| case | source | compared | result | status |
|---|---|---|---|---|
| 6 | `tracy_2020` | terminal-phase $V(H)$, 0–35 km, of 6100 km ballistic trajectories | minimum-energy trajectory within 42.8 m/s RMS, nothing fitted | model comparison |
| 7 | `acton_2015` | $H(x)$ and $H(V)$ of Acton's model trajectories of the two HTV-2 routes | from the start of the glide: within 0.25 km RMS; from entry: 15–20 km RMS | model comparison; partial from entry (no pull-up control) |
| 8 HIFiRE-1 | `kimmel_2007`, `stanfield_2015` | apogee altitude and time of the computed pre-flight trajectory | +3.17 km and +2.0 s; with $\Gamma$ fitted to the ascent, +0.12 km and +0.4 s | model comparison |
| 8 HyShot II | `kimmel_2007`, `heppenheimer_2007` | apogee altitude and time of the computed trajectory; $H(t)$, $V(t)$, $\Gamma(t)$ to 36 km | −2.7 km and −0.6 s with the published start $\Gamma$; $H(t)$ within 2.0 km RMS | model comparison |
| 8 HIFLIER | `borg_2025_hiflier`, `borg_2025` | apogee altitude and time, and impact time, of the predicted pre-flight trajectory | −3.9 km and −1.9 s; impact −3.7 s | model comparison; descent shape limited by constant $B$ |
| 8 STORT | `gulhan_2023`, `gulhan_2022` | apogee altitude and time, $H(t)$ and $V(t)$ of the flown trajectory | +0.0 km and +0.2 s; $H(t)$ within 0.27 km RMS, $V(t)$ 0.09 km/s RMS | flight comparison; descent $V(t)$ limited by constant $B$ |
| 8 BOLT-II | `berry_2023`, `wirth_2024` | $H(t)$ and $M(t)$ of the best estimated trajectory in the ascent and descent test windows | descent (fitted) 0.31 km RMS; ascent (not fitted) 0.38 km RMS; apogee not published | partial: no apogee or range published |
| 8 BOLT-1B | `mckiernan_2025` | apogee altitude, $H(t)$ and $M(t)$ of the best estimated trajectory in the descent windows, impact range | apogee −2.3 km; descent 0.29 km RMS; range +68 km | partial: the published speed, apogee and range are not consistent with each other |

Status: *model comparison* means agreement with another computed trajectory
within the stated numbers; *flight comparison*, agreement with a published
as-flown trajectory. *Partial* means the comparison is limited by the model
(case 7 from entry) or by what the source publishes (BOLT-II, BOLT-1B), for
the reason given.

### Case 6: ballistic trajectories over 6100 km

**Source.** `tracy_2020`: C. L. Tracy, D. Wright, *Modeling the Performance
of Hypersonic Boost-Glide Missiles*, Science & Global Security 28(3),
135–170, 2020, doi:10.1080/08929882.2020.1864945. Fig. 9 (left panel), and
endnote 50 for the ballistic coefficient.

**Set-up.** Spherical, non-rotating Earth (as Tracy), US76, $B$ = 12 200 kg/m²,
no lift. The minimum-energy trajectory (MET) starts at the minimum-energy
burnout state of the vacuum arc ([verification case 3](verification.md)), so
nothing is fitted. Tracy gives no burnout angle for the depressed trajectory
(DT), so it is fitted to the DT curve. Compared: $V$ at equal $H$ over
0–35 km.

| run | burnout $\Gamma$ [deg] | apogee [km] | ground range [km] | RMS $\Delta V$, 0–35 km [m/s] |
|---|---|---|---|---|
| MET (nothing fitted) | 31.301 | 1109.8 | 6099.8 | 42.8 |
| DT (burnout $\Gamma$ fitted) | 8.001 | 226.3 | 6069.2 | 81.1 |
| DT, $\Gamma$ − 2° | 6.001 | 167.7 | 6032.0 | 309.9 |
| DT, $\Gamma$ + 2° | 10.001 | 286.5 | 6084.9 | 256.6 |
| lifting DT, $L/D$ 1, bank 180° (assumed) | 8.001 | 226.3 | 5954.5 | 56.3 |

The MET agrees with Tracy's curve to 43 m/s RMS with no fitted parameter.
The lifting DT reproduces Tracy's curve only with lift pointed down (bank
180°, an assumption: the source gives no control law). With bank 0° it flies
to 8840 km and does not match.

### Case 7: HTV-2 glide trajectories

**Source.** `acton_2015`: J. M. Acton, *Hypersonic Boost-Glide Weapons*,
Science & Global Security 23(3), 191–219, 2015,
doi:10.1080/08929882.2015.1087242. Fig. 4 and Tables 2–5. The launch azimuths
of the rotation study are from `huynh_2009`: T. Huynh, J. Kriz, *Final
Environmental Assessment for Hypersonic Technology Vehicle 2 Flight Tests*,
Defense Technical Information Center, 2009, doi:10.21236/ada640309.

**Set-up.** Acton's curves come from his own model, fitted to sparse points.
They are not measured trajectories. The vehicle here has constant $L/D$ and
$B$, fitted per route by least squares on $H(x)$ and $H(V)$ (spherical,
non-rotating Earth, US76). Two start points: the first digitized point (main
variant), or Acton's start of the equilibrium glide (glide variant).

| variant | route | $L/D$ | $B$ [kg/m²] | RMS $H(x)$ / $H(V)$ [km] |
|---|---|---|---|---|
| main | A | 2.595 | 10 902 | 20.1 / 15.8 |
| main | B | 2.419 | 19 594 | 21.8 / 14.4 |
| glide | A | 2.491 | 10 870 | 0.25 / 0.27 |
| glide | B | 2.027 | 10 943 | 0.23 / 0.24 |
| glide, bank 36° (Acton's) | B | 2.506 | 10 943 | 0.23 / 0.24 |
| Acton | A / B | 2.6 | 13 000 | (his Tables 3 and 5) |

From the start of the glide, the fit is within 0.3 km RMS, with $L/D$ 2.49–2.51
against Acton's 2.6. From entry, a constant-$L/D$ glider at bank 0 cannot
follow Acton's pull-up into the glide: it enters a phugoid, and the fit is
poor (15–20 km RMS). Acton does not specify that control in the parts read,
and this tool has no guidance. Rotation study (glide variant, launch azimuth
260–300°): the range is 308–335 km (route A) and 451–499 km (route B)
shorter than on the non-rotating Earth.

### Case 8: sounding-rocket flights

Six flights. Each runs unpowered from the burnout of the last stage, through apogee and
descent.

**Common set-up.**

- Spherical, rotating Earth.
- A generic vehicle with constant $B$ and no lift.
- The launch sites' coordinates are assumed (not in the library).
- Where the launch azimuth is not published it is assumed, and swept over 0–315°.

**Per-flight inputs.** These differ with what the source publishes:

- **Start angle.**
  - from the published $\Gamma$ curve (HyShot II);
  - from the slope of the digitized $H(t)$ (HIFiRE-1, HIFLIER, STORT);
  - fitted to the timing of the descent (BOLT-II, BOLT-1B).
- **$B$.**
  - fitted on $V(H)$ of the descent, so a timing offset does not enter;
  - assumed where the data do not determine it (HyShot II).
- **Atmosphere.**
  - the one the source names (US76 for STORT);
  - US76 for the pre-flight predictions;
  - CIRA86 for the launch month and latitude where the source used an unpublished best
    estimated atmosphere (BOLT-II, BOLT-1B), with US76 as a variant.

**BOLT altitudes.** The BOLT papers publish Mach and Reynolds number but no altitude.
$H(t)$ is derived from $Re_1/M = \rho a/\mu$, which depends on the altitude only, and then
$V = M a(H)$. For BOLT-II, Wirth et al.'s Fig. 5 plots the same trajectory against altitude
in the best estimated atmosphere; the derived altitudes agree with it within 0.25 km
(22–32 km).

**HIFiRE-1.** `kimmel_2007`: R. Kimmel, D. Adamczak, D. Gaitonde, A. Rougeux,
J. Hayes, *HIFiRE-1 Boundary Layer Transition Experiment Design*, 45th AIAA
Aerospace Sciences Meeting and Exhibit, AIAA 2007-534, 2007,
doi:10.2514/6.2007-534, Fig. 2 (a computed pre-flight trajectory). The
burnout time is from `stanfield_2015`: S. A. Stanfield, R. L. Kimmel,
D. Adamczak, T. J. Juliano, *Boundary-Layer Transition Experiment During
Reentry of HIFiRE-1*, Journal of Spacecraft and Rockets 52(3), 637–649, 2015,
doi:10.2514/1.a33197.

**HyShot II.** `kimmel_2007`, Fig. 2 (computed: altitude, Mach number and
flight-path angle), with the launch and the powered scramjet descent below
36 km from `heppenheimer_2007`: T. A. Heppenheimer, *Facing the Heat
Barrier: A History of Hypersonics*, 2007. The run stops at 36 km.

**HIFLIER.** `borg_2025_hiflier`: M. P. Borg, D. W. Adamczak, A. J. Culler,
M. D. Kurtz, *HIFLIER Hypersonic Flight Experiment: Design, Analysis, and
Ground Test*, AIAA SciTech 2025 Forum, AIAA 2025-0733, 2025,
doi:10.2514/6.2025-0733, Fig. 1 (the predicted trajectory). The launch site
and the burnout as flown are from `borg_2025`: M. P. Borg, D. W. Adamczak,
M. W. Tufts, *HIFLIER Hypersonic Flight Experiment: Ascent Results*, AIAA
SciTech 2025 Forum, AIAA 2025-0734, 2025, doi:10.2514/6.2025-0734.

**STORT.** `gulhan_2023`: A. Gülhan, D. Hargarten, M. Zurkaulen, F. Klingenberg,
F. Siebe, S. Willems, G. Di Martino, T. Reimer, *Selected results of the
hypersonic flight experiment STORT*, Acta Astronautica 211, 333–343, 2023,
doi:10.1016/j.actaastro.2023.06.034, Fig. 11 (flown altitude and velocity) and
the burnout and apogee states in its text. Also `gulhan_2022`: A. Gülhan et al.,
*Objectives and Achievements of the Hypersonic Flight Experiment STORT*, 73rd
International Astronautical Congress, IAC-22,D2,6,7,x69473, 2022. Andøya,
26 June 2022; launch azimuth 330° (published).

**BOLT-II.** `berry_2023`: S. A. Berry, *BOLT II Roughness-Side Flight Results*,
AIAA SciTech 2023 Forum, AIAA 2023-0684, 2023, doi:10.2514/6.2023-0684, Fig. 6
(Mach and unit Reynolds number in the ascent and descent test windows, best
estimated trajectory). The altitude check is from `wirth_2024`: J. M. Wirth,
R. D. W. Bowersox, A. T. Dufrene, T. P. Wadhams, *Measurements of Natural
Turbulence During the BOLT II Flight Experiment*, Journal of Spacecraft and
Rockets 61(5), 1281–1292, 2024, doi:10.2514/1.a35868, Fig. 5. Wallops,
21 March 2022; CIRA86 for March at 38° N.

**BOLT-1B.** `mckiernan_2025`: G. McKiernan, C. Butler, T. Wolf, P. Kathrotiya,
P. Kutty, J. Melcher, B. M. Wheaton, D. W. Adamczak, *Initial Results of the
BOLT-1B Flight Experiment*, AIAA SciTech 2025 Forum, AIAA 2025-1339, 2025,
doi:10.2514/6.2025-1339, Fig. 9 (Reynolds and Mach number in the ascent and
descent windows, best estimated trajectory) and the GPS maximum velocity
(2140 m/s), apogee (254 km) and impact range (185 km) in its text. Andøya,
2 September 2024; CIRA86 for September at 69° N.

| flight | reference apogee | start $\Gamma$ | $B$ [kg/m²] | apogee, difference | other comparisons |
|---|---|---|---|---|---|
| HIFiRE-1 | 275.82 km at 261.3 s | 71.92° (slope) | 4177 | +3.17 km, +2.0 s | $\Gamma$ fitted to the ascent: +0.12 km, +0.4 s |
| HyShot II | 313.92 km at 278.9 s | 71.48° (published) | 4000 (assumed) | −2.74 km, −0.6 s | $H(t)$ 1.98 km RMS; 36 km on descent −0.3 s |
| HIFLIER | 201.09 km at 222.5 s | 84.68° (slope) | 6294 | −3.90 km, −1.9 s | impact −3.7 s; $H(t)$ 4.3 km RMS |
| STORT | 38.00 km at 129.7 s | 4.54° (slope) | 10126 | +0.00 km, +0.2 s | $H(t)$ 0.27 km RMS; $V(t)$ 0.09 km/s RMS |
| BOLT-II | not published | 72.81° (descent timing) | 15094 | model: 184.5 km at 215.2 s | descent $H(t)$ 0.31 km RMS; ascent $H(t)$ 0.38 km RMS (not fitted) |
| BOLT-1B | 254 km | 74.11° (descent timing) | 9168 | −2.28 km | descent $H(t)$ 0.29 km RMS; range 253 vs 185 km |

**HIFiRE-1** agrees within 3.2 km and 2 s, and within 0.1 km and 0.4 s with $\Gamma$
fitted to the ascent. The launch azimuth moves the apogee by −1.8 to +1.9 km, and
$\Gamma$ ± 2° by −4.9/+4.5 km.

**HyShot II.**

- With the flight-path angle the figure publishes, the apogee is within 2.7 km and 0.6 s.
- The 34.5 km deficit reported earlier came from a digitized altitude curve that was about
  3 km low near burnout. Its local slope gave a start angle 10° too shallow.
- The remaining difference is within the uncertainty of the speed, which is derived from
  the Mach number in an unknown atmosphere: the kinematic speed gives +2.0 km.
- $\Gamma$ ± 2° moves the apogee by −6.0/+5.5 km.

**HIFLIER.**

- Digitized again from the figure's vector paths, the apogee is within 3.9 km and 1.9 s,
  and the impact within 3.7 s.
- The earlier comparison (−30 km, −42 s) used a digitized curve whose time axis was
  stretched by 12 %.
- The descent shape differs: the reference decelerates earlier and more gently than a body
  of constant $B$.

**STORT.**

- The apogee and its time agree within the digitizing resolution, as does the speed at the
  apogee (+7 m/s).
- On the descent, one $B$ cannot match both $H(t)$ and $V(t)$. The flown velocity drops
  earlier than that of a constant-$B$ body, up to 0.2 km/s, as expected from a Mach-dependent
  drag coefficient of the finned stage.

**BOLT-II.**

- The descent window fixes $\Gamma$. The ascent window then agrees within 0.38 km RMS,
  falling 1.4 km behind at its end (41 km).
- $\Gamma$ fitted to the ascent window instead misses the descent window by 16 km RMS.
  Starting at the speed maximum, a drag-only body cannot match both windows; residual thrust
  after the speed maximum is a likely cause.
- The papers publish no apogee or range.

**BOLT-1B.**

- With the published maximum velocity and the $\Gamma$ the descent timing requires, the
  apogee is 2.3 km below the published 254 km. The descent agrees within 0.3 km RMS down
  to the loss of signal.
- The range from burnout is 253 km against the published 185 km downrange. Reaching 185 km
  at the same vertical speed needs 2102 m/s instead of 2140 m/s.
- The published speed, apogee and range are therefore not consistent with each other for
  unpowered point-mass flight. The paper does not say how the speed and the range are
  defined (for example, inertial speed).
