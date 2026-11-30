# Security

Report a vulnerability privately, never in a public issue. On the
repository's **Security** tab, choose **Report a vulnerability**. Only
the maintainers see the report.

What counts, for the suite

- a result, manifest, log kept with a run, plot or table that holds a
  host name, an IP or MAC address, a machine or instance id, an account
  or project id, a serial number, a UUID or a secret;
- a password or key written where another user of the machine can read
  it, or sent anywhere off the machine;
- a downloaded dataset or tool loaded without its pinned checksum or
  commit being checked;
- a server the suite starts that listens beyond the loopback address, or
  that a user of the machine can reach without the access the suite
  means to give;
- a step the suite runs as root that a plan, a dataset or another user's
  file can turn to running other code.

A wrong number, a failed unit or a machine left unclean with no attacker
is a bug. Report it with the **Bug** or **Measurement** form. A
vulnerability of a database system goes to that system's project.

Say in the report what an attacker needs, what they gain, the commit you
tested (`git rev-parse --short=12 HEAD`), and the smallest steps that
show it.

You will hear back within a week. The fix is made in private and
published with an advisory that credits you, unless you ask not to be
named.
