"""
Physical constants of the Earth, in one place.

Every other module takes the planet constants from here. The values are the
WGS 84 defining parameters as printed in the WGS 84 report (library key
``nima_2000``):

    National Imagery and Mapping Agency, Department of Defense World Geodetic
    System 1984: Its Definition and Relationships with Local Geodetic Systems,
    NIMA TR8350.2, 3rd ed., Amendment 1, 3 January 2000.

The standard gravity g0, used only to express accelerations in units of g0
and for the isothermal exponential atmosphere, is the US Standard Atmosphere
1976 value (library key ``noaa_1976``), the same number atmosphere-models uses.
"""

# --------------------------------------------------
# WGS 84 defining parameters: nima_2000, Table 3.1, p. 3-5
# --------------------------------------------------

# semi-major axis a [m]: Table 3.1, and eq (3-1), p. 3-2; used as the radius
# R_E of the spherical Earth
EARTH_RADIUS = 6378137.0

# angular velocity of the Earth omega [rad/s]: Table 3.1 and eq (3-6), p. 3-4
EARTH_ROTATION_RATE = 7292115.0e-11

# Earth's gravitational constant GM [m^3/s^2], mass of the atmosphere included:
# Table 3.1 and eq (3-3), p. 3-3
EARTH_GRAVITATIONAL_PARAMETER = 3986004.418e8

# --------------------------------------------------
# WGS 84 derived geometric constant: nima_2000, Table 3.3, p. 3-6
# (not used by default; listed for users who prefer a mean radius)
# --------------------------------------------------

# mean radius of the semi-axes R1 = (2a + b)/3 [m]
EARTH_MEAN_RADIUS = 6371008.7714

# --------------------------------------------------
# US Standard Atmosphere 1976: noaa_1976, Table 2, p. 2
# --------------------------------------------------

# sea-level acceleration of gravity g0 [m/s^2]
STANDARD_GRAVITY = 9.80665

# --------------------------------------------------
# citation keys (library.bib) of the constants above, for the provenance
# --------------------------------------------------
CITATIONS = {
    "earth_constants": "nima_2000 (Table 3.1, p. 3-5)",
    "standard_gravity": "noaa_1976 (Table 2, p. 2)",
}
