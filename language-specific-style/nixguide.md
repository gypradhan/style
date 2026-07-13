# Nix Style Guide

Table of Contents

  * 1 Background
    * 1.1 Guiding Philosophy
    * 1.2 Terminology
    * 1.3 Tooling
  * 2 Language Rules
    * 2.1 `let … in`
    * 2.2 `with`
    * 2.3 `inherit`
    * 2.4 `rec` Attribute Sets
    * 2.5 Functions
    * 2.6 `lib` Helpers
    * 2.7 Conditionals and Optionals
    * 2.8 Errors
    * 2.9 Imports and Composition
    * 2.10 Platform Checks
    * 2.11 Strings and Escaping
    * 2.12 Shell Hooks
  * 3 Style Rules
    * 3.1 Formatting
    * 3.2 Line Length
    * 3.3 Attrset Layout
    * 3.4 Naming
      * 3.4.1 Option and Attribute Names
      * 3.4.2 User-Facing Names
      * 3.4.3 Boolean Toggles
      * 3.4.4 File Names
      * 3.4.5 Risk-Revealing Names
    * 3.5 Comments
    * 3.6 File and Directory Organization
  * 4 Flakes and Layering
    * 4.1 Thin Flakes
    * 4.2 Inputs
    * 4.3 Reusable Code vs Concrete Resources
    * 4.4 Components and Profiles
    * 4.5 Public Surfaces
    * 4.6 Contract Modules and Behavior Modules
    * 4.7 Aggregate Contributors
    * 4.8 Profile-Owned Policy
    * 4.9 Identity and State Ownership
  * 5 Validation and Review
    * 5.1 Honest Validation
    * 5.2 Negative Tests
    * 5.3 High-Risk Runtime Validation
    * 5.4 Review Rules
  * 6 Patterns and Examples
    * 6.1 Thin Flake
    * 6.2 Reusable Component
    * 6.3 Deployable Profile
    * 6.4 Concrete Resource
    * 6.5 Contract Plus Behavior
    * 6.6 Fail-Loud Validation
  * 7 Parting Words

## 1 Background

Nix is a functional, lazily evaluated language used to describe packages,
development environments, operating system configurations, and reusable
configuration libraries. This guide defines the house style for writing Nix code
that is explicit, reviewable, and safe to evolve.

This guide is deliberately broader than syntax. Most Nix maintenance cost comes
from structure, ownership, layering, and truthfulness about what has actually
been validated. Good Nix style therefore includes how you organize flakes, where
you place real-world identity, how you expose public surfaces, and how you write
checks without lying to yourself.

### 1.1 Guiding Philosophy

Keep It Stupid Simple (KISS). This is the primary rule. Every other rule in this
guide exists to protect it.

  * **Prefer boring Nix over clever Nix.** A future reader should understand the
    code at a glance.
  * **Prefer explicit ownership over ambient behavior.** A reader should be able
    to point to the line that introduced a package, value, policy decision, or
    destructive behavior.
  * **Prefer shallow, honest structure over abstract machinery.** If a helper,
    folder, or pattern hides real control flow or ownership, it is probably a
    bad abstraction.
  * **Prefer thin entrypoints and reusable internals.** Top-level flakes are
    wiring. Reusable logic belongs in reusable code.
  * **Prefer fail-loud contracts over silent fallback.** Invalid configurations
    should stop with actionable errors.
  * **Prefer reviewable boundaries over accidental APIs.** Internal building
    blocks are not public surfaces unless you deliberately make them public.
  * **Prefer honest validation over synthetic confidence.** Evaluation success is
    not the same thing as runtime truth.

When a rule below and KISS appear to conflict, KISS wins.

### 1.2 Terminology

In this guide, unless otherwise clarified:

  1. The terms _must_, _must not_, _should_, and _should not_ are normative.
  2. An _attrset_ is a Nix attribute set: `{ key = value; }`.
  3. A _flake_ is a Nix project with explicit inputs, a lock file, and typed
     outputs.
  4. A _component_ is a small reusable unit with one concern.
  5. A _profile_ is a supported composition of reusable units.
  6. A _resource_ or _instance_ is a concrete consumer of reusable code.
  7. A _catalog_ or _library_ is a reusable exported code surface.
  8. A _contract module_ defines option/schema surface only.
  9. A _behavior module_ implements behavior against an explicit contract.
  10. A _public surface_ is the set of names and interfaces that consumers are
      allowed to depend on.
  11. _Fail-loud validation_ means invalid configurations produce actionable
      errors instead of silent skipping, magical fallback, or confusing
      downstream failures.

These terms are intentionally abstract. They describe reusable patterns, not one
particular framework.

### 1.3 Tooling

Use the standard toolchain. Do not hand-maintain what a tool can maintain.

Tool | Purpose | Requirement
---|---|---
[`nixfmt`](https://github.com/NixOS/nixfmt) | Canonical formatting. | Required.
[`statix`](https://github.com/oppiliappan/statix) | Anti-pattern linting. | Recommended.
[`deadnix`](https://github.com/astro/deadnix) | Dead code detection. | Recommended.
`nix flake check` | Flake evaluation and checks. | Required before merge.

  * Format on save and in CI.
  * Run linting often enough that dead code and pointless indirection do not
    accumulate.
  * Treat warnings in high-risk code as real work, not decoration.

## 2 Language Rules

### 2.1 `let … in`

Use `let … in` only when it earns its keep.

#### 2.1.1 Decision

Reach for `let … in` when:

  * a value is reused;
  * the name materially explains intent;
  * the language requires local binding structure;
  * breaking an expression into steps clearly improves readability.

Do not front-load a pile of one-use bindings just because you can.

```nix
# Yes: the names explain reusable concepts.
let
  supportedSystems = [ "x86_64-linux" "aarch64-darwin" ];
  mkPkgs = system: import nixpkgs { inherit system; };
in
lib.genAttrs supportedSystems (system: mkPkgs system)
```

```nix
# No: single-use noise.
let
  name = "dev";
in
{
  devShells.x86_64-linux.${name} = pkgs.mkShell { };
}
```

### 2.2 `with`

Avoid `with`.

#### 2.2.1 Decision

Do not use `with` to introduce package sets, library scopes, or broad ambient
namespaces. It hides origin, weakens greppability, and makes tooling worse.

```nix
# No: origin is hidden.
with pkgs; [ git ripgrep fd ]
```

```nix
# Yes: explicit and greppable.
[ pkgs.git pkgs.ripgrep pkgs.fd ]
```

Narrow exceptions such as legacy `with lib;` patterns may exist in old code, but
new code should prefer explicit names.

### 2.3 `inherit`

Use `inherit` sparingly.

#### 2.3.1 Decision

Use `inherit` when it removes obvious repetition in a small, related group.
Avoid large `inherit` walls that turn code into a bag of forwarded names.

```nix
{
  inherit system;
  inherit (pkgs) git nixfmt;
}
```

```nix
# No: too much hidden forwarding.
{
  inherit a b c d e f g h i j;
}
```

### 2.4 `rec` Attribute Sets

Avoid `rec`.

#### 2.4.1 Decision

`rec` makes capture easier, infinite recursion easier, and ownership less
obvious. Lift shared values into `let` bindings instead.

```nix
# No.
rec {
  version = "1.2.0";
  pname = "tool-${version}";
}
```

```nix
# Yes.
let
  version = "1.2.0";
in
{
  inherit version;
  pname = "tool-${version}";
}
```

### 2.5 Functions

Prefer attribute-set arguments with named fields.

#### 2.5.1 Decision

  * Prefer `{ pkgs, lib, ... }:` over positional currying for configurable
    reusable functions.
  * Give optional parameters defaults at the parameter site.
  * Use `...` when callers legitimately pass a superset of arguments.
  * Keep function signatures honest. If a function only needs `pkgs`, do not
    pretend it needs a giant ambient context.

```nix
{
  pkgs,
  lib,
  enableDocs ? false,
  ...
}:
{
  packages =
    [ pkgs.git ]
    ++ lib.optionals enableDocs [ pkgs.mdbook ];
}
```

### 2.6 `lib` Helpers

Prefer standard `lib` helpers over hand-rolled logic.

#### 2.6.1 Decision

Reach for the common helpers first.

Helper | Use it for
---|---
`lib.optionals cond xs` | Conditionally include list items.
`lib.optional cond x` | Conditionally include one item.
`lib.optionalString cond s` | Conditionally include a string fragment.
`lib.unique xs` | Deduplicate a merged list.
`lib.mkIf cond attrs` | Conditionally include attrs in module code.
`lib.escapeShellArg s` | Escape user-configurable shell values.

```nix
packages =
  [ pkgs.git ]
  ++ lib.optionals cfg.devTools [ pkgs.ripgrep pkgs.fd ];
```

Do not write custom list-merging noise when `lib` already says exactly what you
mean.

### 2.7 Conditionals and Optionals

Model optional features as simple booleans and assemble optional content with
the standard helpers.

#### 2.7.1 Decision

  * Prefer positive booleans.
  * Build list fragments with `lib.optionals`.
  * Build string fragments with `lib.optionalString`.
  * Avoid deep `if` ladders when independent toggles express the logic more
    clearly.

### 2.8 Errors

Fail loudly, precisely, and early.

#### 2.8.1 Decision

When a value is unsupported, throw an error that names:

  * the bad value;
  * the option or interface it violated;
  * the allowed values or expected shape.

```nix
packageManager =
  if cfg.packageManager == "pnpm" then
    pkgs.nodePackages.pnpm
  else if cfg.packageManager == "npm" then
    pkgs.nodejs
  else
    throw "component 'node': unsupported packageManager '${cfg.packageManager}' (expected 'pnpm' or 'npm')"
```

Do not defer invalid input into a later, more confusing failure.

### 2.9 Imports and Composition

Compose code explicitly.

#### 2.9.1 Decision

  * Import functions and call them with explicit arguments.
  * Do not rely on ambient globals, angle-bracket imports, or hidden channels in
    reusable code.
  * Keep composition visible at deliberate merge points.
  * Do not scatter real ownership across many tiny helpers unless that split
    improves clarity.

```nix
import ./components/git.nix {
  inherit pkgs lib;
  userName = "Ada";
}
```

### 2.10 Platform Checks

Make platform logic explicit.

#### 2.10.1 Decision

Prefer platform predicates over manual string parsing.

```nix
packages =
  [ pkgs.git ]
  ++ lib.optionals pkgs.stdenv.hostPlatform.isLinux [ pkgs.inotify-tools ]
  ++ lib.optionals pkgs.stdenv.hostPlatform.isDarwin [
    pkgs.darwin.apple_sdk.frameworks.CoreServices
  ];
```

### 2.11 Strings and Escaping

Escape shell-interpolated values rigorously.

#### 2.11.1 Decision

  * Use `'' … ''` for multi-line shell text.
  * Escape every user-configurable shell value with `lib.escapeShellArg`.
  * Do not assume quotes in a shell snippet are sufficient protection.

```nix
shellHook = ''
  git config --local user.name ${lib.escapeShellArg cfg.gitName}
  git config --local user.email ${lib.escapeShellArg cfg.gitEmail}
'';
```

### 2.12 Shell Hooks

Keep shell hooks local, light, and honest.

#### 2.12.1 Decision

Shell hooks may:

  * print tool versions;
  * export small environment variables;
  * apply local configuration;
  * confirm that the shell is ready.

Shell hooks must not:

  * perform heavy setup;
  * mutate global state;
  * fetch the network by default;
  * pretend to be installation systems.

## 3 Style Rules

### 3.1 Formatting

`nixfmt` is the source of truth.

#### 3.1.1 Decision

Every Nix file must be `nixfmt`-clean. Do not hand-format around the formatter.
If formatted code reads badly, simplify the expression instead of fighting the
layout.

### 3.2 Line Length

Defer to formatter defaults.

Long lines are usually a sign of dense expressions or bad naming, not a reason
to start manual wrapping wars.

### 3.3 Attrset Layout

Let `nixfmt` own attrset layout.

Use one attribute per line in multi-attribute sets. Do not align `=` signs by
hand or add decorative whitespace.

### 3.4 Naming

#### 3.4.1 Option and Attribute Names

Use `camelCase` for options and internal configuration attributes.

```nix
gitName
gitEmail
rootSubvolume
packagePolicy
```

#### 3.4.2 User-Facing Names

Use `kebab-case` for names users type or see:

  * profiles
  * components when exported by name
  * resources
  * dev shells
  * files other than conventional fixed names

```text
server-vm
developer-home
storage-options-core
```

#### 3.4.3 Boolean Toggles

Prefer plain positive booleans.

```nix
prettier = true;
secureBoot = true;
```

Avoid weak names like `useThing` or `doThing` when a noun or adjective states
the feature more clearly.

#### 3.4.4 File Names

  * `flake.nix` and `default.nix` keep their conventional names.
  * Other files use `kebab-case`.
  * File names should describe capability or contract honestly.

#### 3.4.5 Risk-Revealing Names

Name high-risk code so the risk is visible.

Examples:

  * `storage-options-luks.nix` is better than `shared-storage.nix`
  * `impermanence-btrfs.nix` is better than `rollback.nix`
  * `ssh-server.nix` is better than `ssh.nix` when client and server behavior
    differ materially

Do not use vague mechanism buckets or generic helper names when the code has
real operational consequences.

### 3.5 Comments

Comments must explain contracts, ownership, or risk.

Good comment topics:

  * why a boundary exists;
  * what a module owns;
  * why a dangerous value must be supplied elsewhere;
  * what validation assumptions still remain outside evaluation.

Bad comment topics:

  * narrating obvious syntax;
  * stale migration notes;
  * commented-out code;
  * marketing language.

High-risk storage, persistence, and security code deserves better comments than
ordinary package lists.

### 3.6 File and Directory Organization

Organize by capability and ownership, not by fuzzy mechanism.

Prefer layouts like:

```text
catalog/
  components/
    base/
    development/
    network/
    persistence/
    security/
    storage/
    system/
  profiles/
    devshells.nix
    hosts.nix
    homes.nix
    users.nix

resources/
  hosts/
  homes/
  users/
  devshells/
```

#### 3.6.1 Decision

  * Group reusable code by domain or capability.
  * Keep destructive storage, persistence, security, and system policy visually
    distinct.
  * Avoid broad buckets like `settings`, `programs`, or `misc` when they hide
    ownership.
  * Prefer shallow capability buckets over giant flat trees once discoverability
    starts to suffer.
  * Split files when a file owns multiple unrelated concerns or mixes schema,
    policy, and behavior.
  * Merge files when the split is purely decorative and forces a reader to chase
    definitions with no gain.

#### 3.6.2 Contract vs Behavior Placement

When a concern is high-risk or highly parameterized:

  * keep contract/schema modules separate from behavior modules;
  * name schema files as contracts;
  * make behavior files consume explicit contract values.

This reduces hidden assumptions and makes review easier.

## 4 Flakes and Layering

### 4.1 Thin Flakes

Top-level flakes are wiring, not implementation dumps.

Their job is to:

  * declare inputs;
  * bridge reusable code into the local flake;
  * expose concrete outputs;
  * declare concrete resources when applicable.

Do not bury large implementation graphs directly in `flake.nix` unless the
project is genuinely trivial.

### 4.2 Inputs

Keep inputs minimal, explicit, and portable.

  * Declare only what you use.
  * Use `follows` to deduplicate `nixpkgs` and related shared inputs.
  * Prefer portable relative paths for local composition.
  * Do not ship absolute local filesystem paths in reusable code.

```nix
inputs = {
  nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
  catalog.url = "path:../catalog";
  helper = {
    url = "github:vendor/helper";
    inputs.nixpkgs.follows = "nixpkgs";
  };
};
```

### 4.3 Reusable Code vs Concrete Resources

This boundary is one of the most important style rules in this guide.

Reusable code must not carry:

  * org-specific identities;
  * machine-local secrets;
  * install-history assumptions;
  * concrete hostnames, user names, disk identities, or secret repositories
    unless those are the explicit contract.

Concrete resources own:

  * real identities;
  * secret sources;
  * deployment-specific values;
  * final declared combinations that are actually built or deployed.

Do not let reusable code lie by pretending someone else's machine history is a
general default.

### 4.4 Components and Profiles

A component is a single concern. A profile is a supported composition.

#### 4.4.1 Decision

  * Components are implementation pieces.
  * Profiles are the public-facing bundles most consumers should instantiate.
  * Consumers should usually select supported profiles, not assemble internal
    building blocks ad hoc.
  * If a component only makes sense as part of a larger composition, treat it as
    internal.

### 4.5 Public Surfaces

Make public surfaces deliberate.

  * Public names should be stable, documented, and reviewable.
  * Internal components should not accidentally become consumer-facing API.
  * Profile names are usually public-facing.
  * Implementation details are allowed to change more aggressively than public
    surfaces.

Do not expose internals casually and then discover later that consumers now
depend on your folder accidents.

### 4.6 Contract Modules and Behavior Modules

Split contract from behavior when the distinction matters.

Use a contract module when you need:

  * explicit schema;
  * reusable named values shared by multiple behaviors;
  * high-risk identity propagation;
  * stronger reviewability around destructive settings.

Use a behavior module when you need:

  * actual implementation;
  * package or option effects;
  * logic that consumes contract values.

Do not mix both in one blob when the cost is hidden identity coupling.

### 4.7 Aggregate Contributors

Sometimes one logical resource contributes fragments into another. Keep that
pattern generic and explicit.

#### 4.7.1 Decision

  * The contribution engine should move opaque fragments, not learn domain
    semantics it does not need.
  * Matching rules must be explicit.
  * Invalid targeting, invalid acceptance rules, unknown names, and impossible
    combinations should be hard errors.
  * Silent skipping is usually the wrong default for contributor patterns.

### 4.8 Profile-Owned Policy

Low-level reusable pieces consume `pkgs`. Higher-level bundles own package and
policy decisions.

That means:

  * components should not smuggle global package policy;
  * profiles may set package policy, overlays, or defaults for their supported
    composition;
  * resources opt into policy by selecting profiles.

This keeps policy visible at the right level and prevents low-level modules from
silently infecting everything that imports them.

### 4.9 Identity and State Ownership

Identity-bearing values and state-version semantics belong at deliberate layers.

Examples:

  * user names, host names, disk identities, and secret locations usually belong
    in concrete resources or explicit high-level values;
  * reusable code may define the contract for such values, but should not invent
    real identities;
  * required state versions must be set intentionally and owned by the relevant
    layer.

Do not let defaults pretend to know deployment history.

## 5 Validation and Review

### 5.1 Honest Validation

Do not confuse these states:

  * evaluates
  * builds
  * boots
  * survives reboot
  * survives destructive lifecycle

They are different claims. Write status documents and review comments
accordingly.

Do not describe placeholder evaluation as meaningful production validation.
Do not ship synthetic checks that create false confidence.

### 5.2 Negative Tests

Negative tests are first-class when the system promises hard errors.

If your code says:

  * unsupported values fail;
  * bad targets fail;
  * missing required identities fail;
  * invalid combinations fail;

then tests should prove those failures stay failures.

### 5.3 High-Risk Runtime Validation

Evaluation is not enough for destructive storage, boot, unlock, rollback, or
other lifecycle-sensitive behavior.

For such code, production-readiness claims require disposable runtime validation.
That is still style guidance, because writing code and docs that blur this line
is bad engineering style.

### 5.4 Review Rules

Review should reject:

  * accidental public APIs;
  * hidden defaults;
  * misplaced ownership of identity or secrets;
  * vague names and fuzzy folder boundaries;
  * “works in eval” being presented as production proof;
  * silent skipping where hard errors are expected.

Review should demand:

  * explicit ownership;
  * honest naming;
  * fail-loud validation;
  * stronger comments in high-risk code;
  * evidence proportional to the risk.

## 6 Patterns and Examples

### 6.1 Thin Flake

```nix
{
  description = "Example resource flake";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";
    flake-parts.url = "github:hercules-ci/flake-parts";
    library.url = "path:../library";
    library.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = inputs:
    inputs.flake-parts.lib.mkFlake { inherit inputs; } {
      imports = [ ./resources.nix ];
    };
}
```

This is wiring. The implementation belongs elsewhere.

### 6.2 Reusable Component

```nix
{ lib, pkgs, config, ... }:
{
  options.settings.git = {
    name = lib.mkOption {
      type = lib.types.str;
      default = "Anonymous";
    };
    email = lib.mkOption {
      type = lib.types.str;
      default = "anon@example.com";
    };
  };

  config = {
    packages = [ pkgs.git ];
    shellHook = ''
      git config --local user.name ${lib.escapeShellArg config.settings.git.name}
      git config --local user.email ${lib.escapeShellArg config.settings.git.email}
    '';
  };
}
```

This component owns one concern and has safe defaults.

### 6.3 Deployable Profile

```nix
{ config, ... }:
{
  imports = [
    config.library.components.base.shell
    config.library.components.development.git
    config.library.components.development.node
  ];

  settings.node = {
    prettier = true;
    typescriptLanguageServer = true;
  };
}
```

The profile composes supported behavior. It is the surface most consumers should
select.

### 6.4 Concrete Resource

```nix
{
  profiles = [ "developer-shell" ];
  systems = [ "x86_64-linux" ];
  values = {
    settings.git = {
      name = "Ada Lovelace";
      email = "ada@example.com";
    };
  };
}
```

The concrete resource owns real identity.

### 6.5 Contract Plus Behavior

```nix
# contract module
{ lib, ... }:
{
  options.settings.storage = {
    device = lib.mkOption {
      type = lib.types.str;
    };
    luksName = lib.mkOption {
      type = lib.types.str;
    };
  };
}
```

```nix
# behavior module
{ config, ... }:
{
  disko.devices.disk.main.device = config.settings.storage.device;
  boot.initrd.luks.devices.${config.settings.storage.luksName}.device =
    "/dev/disk/by-partlabel/root";
}
```

The behavior consumes an explicit contract instead of inventing storage identity
internally.

### 6.6 Fail-Loud Validation

```nix
{ lib, config, ... }:
let
  supportedKinds = [ "server" "workstation" ];
in
{
  assertions = [
    {
      assertion = lib.elem config.settings.kind supportedKinds;
      message =
        "profile 'base-host': settings.kind must be one of "
        + lib.concatStringsSep ", " supportedKinds
        + ", got '${config.settings.kind}'";
    }
  ];
}
```

Bad input should stop here, not several layers later.

## 7 Parting Words

Keep Nix simple, explicit, and honest.

  * Write code a reviewer can trust at a glance.
  * Keep flakes thin.
  * Keep reusable code free of fake universality.
  * Keep identity, policy, and destructive behavior at the correct layer.
  * Keep public surfaces deliberate.
  * Keep validation claims truthful.

_BE CONSISTENT._ If you are editing existing code, follow local conventions
unless they are clearly one of the anti-patterns this guide rejects. Shared
predictability is part of style.
