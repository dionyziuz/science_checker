# Adversarial Mathematical-Physics, QFT & Formal-Verification Trap Catalog (v4.0)

This reference catalog distills **30 high-severity mathematical, physical, asymptotic, structural, and formal-verification failure modes** encountered in mathematical physics (`math-ph`), general relativity / semiclassical gravity (`gr-qc`), high-energy theory (`hep-th`), and quantum information / open quantum systems (`quant-ph`).

Every auditor agent executing **Stages 2–5** of `arxiv-checker` MUST systematically test the manuscript against every applicable trap below—and MUST treat these 30 patterns as a **floor, not a ceiling**, actively fuzzing every quantifier, boundary direction, sign deduction, and definition in the manuscript.

---

## Category I — Postulate, Balance-Law & Perturbation Traps

### Trap 1: Known-Benchmark Perturbation Failure (Unitary / Coherent / Classical Test)
- **Pattern:** A manuscript proposes or imports a general physical postulate (e.g., an entanglement-equilibrium horizon balance law $-\delta\mathcal{A}_{\mathrm{bif}}/4G = \dot{S}_{\mathrm{ent}} = \dot{\mathcal{K}} + \dot{\Delta}_{\mathrm{nonloc}}$ around an excited reference state $\omega_1$) and claims it recovers a known benchmark (e.g., coherent states / classical waves).
- **Failure Mechanism:** Unitary perturbations $U(s) = e^{isX} \in \mathcal{A}$ inside the region's algebra preserve von Neumann / entanglement entropy ($\dot{S}_{\mathrm{ent}} = 0$, or $\mathrm{Tr}([X, \rho_1]\ln\rho_1) = 0$). By the first-law identity, $\dot{\Delta}_{\mathrm{nonloc}} = -\dot{\mathcal{K}}$ identically—canceling the classical energy flux and predicting zero gravitational focusing ($\delta\mathcal{A}_{\mathrm{bif}} = 0$) for classical waves!
- **Mandatory Audit Test:**
  1. Test **every** proposed balance law or variational principle on **both** (a) unitary/coherent perturbations $\omega_{(s)}(\cdot) = \omega_{\mathrm{ref}}(U(s)^*\cdot U(s))$ carrying non-zero classical flux, and (b) non-unitary convex mixtures $(1-s)\omega_{\mathrm{ref}} + s\omega'$ or two-sided Hermitian perturbations.
  2. Build a **random $4\times 4$ density-matrix script** from the raw definition alone ($\Delta_{\mathrm{nonloc}}(\rho, \rho_1) = \mathrm{Tr}[(\rho - \rho_1)(K_{\rho_1} - K_{\mathrm{vac}})]$) and check $\dot{\Delta}_{\mathrm{nonloc}} + \dot{\mathcal{K}}$ numerically under $\dot{\rho} = -i[X, \rho_1]$ vs. $\dot{\rho} = \rho_2 - \rho_1$.

### Trap 2: Frozen Reference Basepoint When Differentiating at $s = s_0 \neq 0$
- **Pattern:** Finding that a functional $F(\omega_{(s)}, \omega_1) = s^2 Q$ has vanishing first derivative at $s = 0$, the author shifts to a "seeded" or "displaced" state $s_0 \neq 0$ and claims the first-order variation around $\omega_{(s_0)}$ is $\left.\frac{d}{ds}\right|_{s=s_0} F(\omega_{(s)}, \omega_1) = 2s_0 Q \neq 0$.
- **Failure Mechanism:** First-order stationarity of relative entropy $\left.\frac{d}{ds}\right|_{s=s_0} S_{\mathrm{rel}}(\omega_{(s)}\|\omega_{\mathrm{ref}}) = 0$ holds **only** when the reference state is $\omega_{\mathrm{ref}} = \omega_{(s_0)}$, **not** $\omega_1$! Conjugating the modular Hamiltonian to $\omega_{(s_0)}$ generates linear field terms that cancel the $2s_0 Q$ cross-term identically, turning $s^2 - s_0^2$ into $(s - s_0)^2$ (zero first derivative of the kernel term at $s = s_0$!).
- **Mandatory Audit Test:** Whenever a derivative is taken at $s = s_0 \neq 0$, re-evaluate the **full** definition $F(\omega_{(s)}, \omega_{(s_0)})$ with the reference updated to $\omega_{(s_0)}$ on a truncated ($N \approx 48$) oscillator / Fock matrix model, and compare against the paper's formula.

### Trap 3: Definition-vs.-Use Drift ("Two Quantities Carrying One Name")
- **Pattern:** Definition 1 defines a quantity $\Delta_{\mathrm{nonloc}}$ once ("throughout this paper"), including linear and bilocal terms, while later prose ("linear terms are absorbed into $\langle T_{UU}\rangle$") or theorems silently use only the **bilocal part** under the same symbol $\Delta_{\mathrm{nonloc}}$.
- **Mandatory Audit Test:** Track every occurrence of every central functional from its formal `Definition` into every `Hypothesis`, `Theorem`, and `Proof`. Flag any silent projection onto quadratic/off-diagonal/connected pieces without a distinct symbol.

### Trap 4: Modular-Flow / Automorphism Invariance Vanishing Identically
- **Pattern:** Writing a non-zero rate as $\left.\frac{d}{ds}\right|_{s=0} S_{\mathrm{rel}}(\omega^s \| \omega_{\mathrm{vac}})$ where $\omega^s$ is either modular flow $\omega \circ \sigma^{\omega}_s = \omega$ or vacuum boost flow $\omega \circ \sigma^{\omega_{\mathrm{vac}}}_s$.
- **Failure Mechanism:** Relative entropy is invariant under all $*$-automorphisms preserving $\omega_{\mathrm{vac}}$: $S_{\mathrm{rel}}(\omega\circ\sigma^{\mathrm{vac}}_s \| \omega_{\mathrm{vac}}\circ\sigma^{\mathrm{vac}}_s) = S_{\mathrm{rel}}(\omega\|\omega_{\mathrm{vac}}) = \text{const}$, so its $s$-derivative is **identically zero**!
- **Mandatory Audit Test:** Check every 1-parameter family $\omega_{(s)}$ to distinguish (a) automorphisms preserving $\omega_{\mathrm{ref}}$ or $\omega_{\mathrm{vac}}$, (b) half-sided modular translations (wedge inclusions), (c) unitary Weyl shifts, and (d) convex mixtures.

---

## Category II — Normalization, Scaling & Literature-Analogy Traps

### Trap 5: Normalization Inversion (Dividing by $\ell^4$ While Ordinary Flux Diverges as $\ell^{-2}$)
- **Pattern:** A localized perturbation $\delta\phi_\ell$ at fixed amplitude $\varepsilon_\phi$ has modular defect $|\Delta_{\mathrm{nonloc}}| \sim \varepsilon_\phi^2 \ell^2 \ln(1/\ell)$. Dividing by a geometric boost moment $\mathcal{I}_{\mathrm{boost}}(\ell) \propto \ell^4$ gives $\mathcal{N}_0(\ell) \sim \varepsilon_\phi^2 \ell^{-2}\ln(1/\ell)$ (or $\Theta(\ln(1/\ell))$ for a decaying spectrum), which the paper declares a "divergent UV obstruction".
- **Failure Mechanism:** At fixed $\varepsilon_\phi$, the probe's **ordinary stress-energy / boost flux** in the *same* normalization is $2\pi\varepsilon_\phi^2/\ell^2$—which diverges **strictly faster** than every normalizable spectrum! Relative to the ordinary flux of the same probe, the physical ratio $\mathcal{R}_{\mathrm{mod}}(\ell) = |\text{defect}| / |\text{ordinary flux}| = \mathcal{O}(\ell^\nu) \to 0$ **vanishes** at short scales, meaning the first law is *recovered*, the exact opposite of the paper's headline claim!
- **Mandatory Audit Test:** For **every** claimed "divergent correction" or "UV obstruction" as $\ell \to 0$, compute the **dimensionless ratio** $|\text{correction}(\ell)| / |\text{leading physical term}(\ell)|$ on the **exact same state/probe**. Plot or tabulate both the paper's normalization and the physical ratio across $\ell/\ell_0 \in [2^{-16}, 2^{-4}]$.

### Trap 6: Cosmetic Dimensional Definitions Built to Mimic Literature Exponents
- **Pattern:** Introducing an auxiliary label like $d_{\mathrm{loc}} := 1 + \nu/2$ so that an input spectrum $\zeta(q) \propto q^{-\nu}$ with response $\ell^{\nu - 2}$ algebraically reads $\ell^{2d_{\mathrm{loc}} - 4}$, then claiming to "derive" or "recover" the $\ell^{2\Delta - d}$ scaling of conformal perturbation theory (Casini–Galante–Myers / Speranza), or baking a logarithm into the input spectrum $q^{-2}\ln(eq\ell_0)$ to claim "recovery of the marginal logarithm".
- **Mandatory Audit Test:**
  1. Check whether $d_{\mathrm{loc}}$ or $\Delta$ corresponds to an actual local operator in the QFT or is merely a renaming of a free input exponent $\nu$.
  2. Check **limit-protocol equivalence**: in small-diamond CFT literature, the **state is fixed** and the **region shrinks** ($\langle\mathcal{O}\rangle, \langle T_{ab}\rangle$ fixed); if the manuscript keeps the region fixed (whole half-plane) and shrinks the **perturbation width $\ell$** at fixed amplitude, the analogy fails!

### Trap 7: Parameter-Holding Ambiguity & "iff" Counterexamples in Multi-Scale Limits
- **Pattern:** Claiming a damped integral $\mathcal{N}_\tau(\ell) \to 0 \iff \alpha > \alpha_c$ where $s_-(\ell) = \sqrt{2}\lambda/\sqrt{\tau\Gamma_\infty} \propto \ell^\alpha$, or calling $\tau\Gamma_\infty = \text{const}$ "naive single-scale scaling".
- **Failure Mechanism:**
  1. Holding $\tau\Gamma_\infty = \text{const}$ while $\lambda \propto \ell$ and $\Gamma_\infty \propto \gamma\lambda^{-3}$ secretly requires fine-tuning $\gamma\tau \propto \ell^3$; holding microscopic $\gamma, \tau$ fixed gives $\alpha = 5/2 > \alpha_c$!
  2. Because $\Gamma_\lambda(r)$ saturates at $\Gamma_\infty$ for $r \gg \lambda$, the far-zone tail contributes $e^{-\tau\Gamma_\infty}\mathcal{N}_0(\ell)$. Take $\lambda = \lambda_0\ell^2$ and $\tau\Gamma_\infty = 10$: then $\alpha = 2 > 3/2$, yet $e^{-10}\ell^{-2} \to +\infty$, falsifying the "iff" unless $\tau\Gamma_\infty - (\beta - 3)\ln(1/\ell) \to +\infty$ is also required!
- **Mandatory Audit Test:** Build an **Explicit Parameter Ledger** stating what microscopic couplings are held fixed vs. scaled, and test extreme off-diagonal power-law combinations ($\lambda \propto \ell^p, \tau\Gamma_\infty \propto \ell^{-q}$) numerically down to $\ell = 10^{-4}$ to try to break every claimed "if and only if".

### Trap 8: Upper Bound Misused to Claim Divergence or Non-Vanishing
- **Pattern:** Proving $|Q(\ell)| \le C \ell^{-2}$ via triangle/Lipschitz inequality and writing "Hence $Q(\ell)$ diverges as $\mathcal{O}(\ell^{-2})$".
- **Failure Mechanism:** An upper bound $\le C\ell^{-2}$ is satisfied by $Q(\ell) \equiv 0$! Proving divergence or non-vanishing requires a **lower bound** (sign-coherence / non-degeneracy, or explicit evaluation away from accidental zeros such as $C_1(\nu_*) = 0$ at $\nu_* \approx 1.86$).

---

## Category III — Functional-Analytic, QFT Domain & Singularity Traps

### Trap 9: Translation-Invariant Infinite-Volume Bogoliubov / Shale–Stinespring Failure
- **Pattern:** Claiming a translation-invariant squeezing generator $G_{\mathrm{sq}} = \frac{1}{2}\int \frac{d^2p_\perp}{(2\pi)^2}\zeta(p_\perp)(Q(p_\perp)P(-p_\perp) + \text{h.c.})$ on $\mathbb{R}^2$ is unitarily implementable on Fock space by Shale's theorem "if and only if $\zeta \in L^2(\mathbb{R}^2)$", and calling $\omega_1$ a normal state with finite $S_{\mathrm{rel}}(\omega_1\|\omega_{\mathrm{vac}}) < \infty$.
- **Failure Mechanism:** Because $G_{\mathrm{sq}}$ commutes with $\mathbb{R}^2$ translations, its pair-creation amplitude is proportional to $\zeta(p_\perp)\delta^{(2)}(p_\perp + p'_\perp)$, which is **never square-integrable** on $\mathbb{R}^2 \times \mathbb{R}^2$ ($\|G_{\mathrm{sq}}\Omega\|^2 \propto \delta^{(2)}(0)\int |\zeta|^2 d^2p_\perp = \infty$; a compact operator commuting with $\mathbb{R}^d$ translations is zero!). By clustering, $\omega_{\mathrm{vac}}$ is the unique translation-invariant normal state on $\mathcal{A}(\mathcal{H}_+)$, so $\omega_1$ is **not normal** and $S_{\mathrm{rel}}(\omega_1\|\omega_{\mathrm{vac}}) = \infty$ (violating Definition 1!).
- **Mandatory Audit Test:** Check every Bogoliubov transformation, trace, or relative entropy on unbounded $\mathbb{R}^d$: if translation-invariant and non-trivial, verify compactification on a torus $\mathbb{T}^d_L$ or spatial localization $\zeta(p, p') \in L^2(\mathbb{R}^d \times \mathbb{R}^d)$.

### Trap 10: Hidden Singularity of the Reference State at the Bifurcation / Boundary Surface
- **Pattern:** Constructing an explicit wedge/horizon mode state $\omega_1$ using wavepackets $h_k(qU)$ with $h_k(0) = 0$ and $h'_k(0) \neq 0$, calling $\omega_1$ a "Hadamard state", and probing $\ell \to 0^+$ at $U \lesssim \ell$ right next to $U = 0$.
- **Failure Mechanism:** Non-vanishing slope $h'_k(0) \neq 0$ makes the two-point function non-smooth across $U = 0$: $\langle{:}T_{UU}(U){:}\rangle_{\omega_1} = \frac{1}{8\pi^2}\int_0^\infty q^3\zeta(q)\Psi(qU)\,dq$ with $\Psi(u) \simeq -32\ln u$ as $u \to 0^+$, so $\langle{:}T_{UU}(U){:}\rangle_{\omega_1}$ diverges logarithmically (or as $U^{\nu-4}$) as $U \to 0^+$! Thus $\omega_1$ is **not Hadamard** in any neighborhood of $U = 0$, and $U \lesssim \ell \to 0^+$ probes the state next to its own singularity rather than a regular point $U_0 > 0$.
- **Mandatory Audit Test:** Whenever an explicit QFT state $\omega_1$ is constructed on a half-space/wedge/horizon $U > 0$, explicitly compute $\langle{:}T_{UU}(U){:}\rangle_{\omega_1}$ (or the renormalized two-point remainder $W_{\omega_1} - W_{\mathrm{vac}}$) as $U \to 0^+$.

### Trap 11: Finite-Interval vs. Half-Infinite Modular Generator Confusion
- **Pattern:** Writing the Bisognano–Wichmann modular Hamiltonian $2\pi\int_{-\ell}^0 (-U)T_{UU}\,dU$ on a truncated finite null segment $(-\ell, 0)$, or double-counting the boost weight via $(-U)T_{ab}\xi^a\xi^b$ where $\xi = U\partial_U$ is already the boost Killing vector ($\propto U^2$!).
- **Failure Mechanism:** Bisognano–Wichmann applies to the **half-infinite** horizon $(0, \infty)$ with affine generator $k^a = (\partial_U)^a$ and weight $2\pi U$. On a finite chiral segment $(0, \ell)$, the vacuum modular weight is $2\pi U(\ell - U)/\ell$, differing by an $\mathcal{O}(1)$ factor on the scale $\ell$!

### Trap 12: Dilation Covariance Mislabelled as Lorentz Boost Invariance
- **Pattern:** Showing $K_{p_\perp/\Lambda}(\Lambda U_1, \Lambda U_2) = K_{p_\perp}(U_1, U_2)$ and calling the kernel or state "invariant under longitudinal Lorentz boosts".
- **Failure Mechanism:** A longitudinal Lorentz boost $(U, V, y) \mapsto (\Lambda U, \Lambda^{-1}V, y)$ leaves transverse coordinates $y$ and transverse momenta $p_\perp$ **fixed**! Rescaling $p_\perp \mapsto p_\perp/\Lambda$ alongside $U \mapsto \Lambda U$ is spacetime **dilation covariance** $(U, y) \mapsto (\Lambda U, \Lambda y)$, not boost invariance.

### Trap 13: Standing-Hypothesis vs. Regime-Parameter Contradiction
- **Pattern:** Theorem 1 assumes $\int_{\mathbb{R}^2}(1 + \|p_\perp\|)|\zeta(p_\perp)|^2\,d^2p_\perp < \infty$ in its header, then Part (iii) analyzes Regime 2 with $\zeta(q) \propto q^{-\nu}$ for $1 < \nu < 2$.
- **Failure Mechanism:** In 2D polar coordinates $d^2p_\perp = 2\pi q\,dq$, $\int^\infty q\cdot q^{-2\nu}\cdot q\,dq = \int^\infty q^{2 - 2\nu}\,dq < \infty \iff 2\nu - 2 > 1 \iff \nu > 3/2$! So $1 < \nu \le 3/2$ violates the theorem's own standing hypothesis!
- **Mandatory Audit Test:** Substitute every sub-case / regime profile into **every** standing integrability/regularity hypothesis of the theorem and check convergence at both $q \to 0$ and $q \to \infty$.

---

## Category IV — Open-System QFT, Cutoff & Asymptotic Calculus Traps

### Trap 14: Omitted Stress-Tensor Channels (Field-Velocity $\dot{\psi}^\dagger\dot{\psi}$ & Pair Creation $a^\dagger a^\dagger$)
- **Pattern:** Showing that GKSL monitoring damps spatial-gradient bilocals $\partial_i\psi^\dagger(z_1)\partial_j\psi(z_2)$ smoothly at coincidence ($\Gamma_\lambda(r) = \mathcal{O}(r^2)$ cancels $H_0(r) \propto r^{-2}$) and concluding that $\langle T_{kk}\rangle$ or $\langle T_{00}\rangle$ stays finite / Hadamard.
- **Failure Mechanism:**
  1. For a real scalar monitored by $\phi$, $[\phi, T_{00}]$ fails to conserve particle number ($a^\dagger a^\dagger$ pair creation).
  2. For a charged scalar monitored by smeared $U(1)$ charge $N_\lambda$, $\dot{\psi}$ carries the same charge as $\psi$, so $\mathcal{L}^*_{\mathrm{mon}}(\dot{\psi}^\dagger_1\dot{\psi}_2) = -\Gamma_\lambda(r)\dot{\psi}^\dagger_1\dot{\psi}_2$. Because the vacuum velocity two-point function has a **fourth-order** pole $H_{\dot{\psi}}(r) = -\frac{1}{2\pi^2 r^4}$, multiplying by $-\Gamma_\lambda(r) \propto -r^2$ leaves an uncancelled $+r^{-2}$ pole ($\Lambda_{\mathrm{EFT}}^2$ quadratic UV heating at $t = 0^+$ for every $\lambda > 0$)!
- **Mandatory Audit Test:** Expand **every** component of $T_{\mu\nu}$ (time derivatives, mixed derivatives, spatial derivatives, normal-ordering subtractions) before accepting any UV-finiteness or Hadamard-preservation claim.

### Trap 15: Switched-Off Free Hamiltonian ($\widehat{H} = 0$) & Frozen-Kernel Proxy Conflation
- **Pattern:** Writing $\mathcal{L}^* = \mathcal{L}^*_{\mathrm{mon}}$ without $i[\widehat{H}, \cdot\,]$ in QFT, or plugging the damped two-point function into the *initial* reference state's modular kernel $K_{\omega_1}$ and calling it the evolved modular defect.
- **Mandatory Audit Test:** Check that $\widehat{H}$ is present in $\mathcal{L}^*$, distinguish exact $\tau = 0$ rates from impulsive ($\tau \ll \lambda$) approximations, and verify that monitoring-induced changes to $\omega_\tau$ and $\omega_{\mathrm{vac}}$ are accounted for.

### Trap 16: Two-Particle Cutoff Boundary-Layer Error ($\mathcal{O}((\Lambda\lambda)^{-1})$ vs. $\mathcal{O}((\Lambda\lambda)^{-2})$)
- **Pattern:** Expanding a pair-creation integral $\iint_{\|\vec{p}\|, \|\vec{q}\| \le \Lambda} d^3p\,d^3k\,e^{-\lambda^2 k^2} f(\vec{p}, \vec{p}-\vec{k})$ at $\Lambda\lambda \gg 1$ by integrating $p \in [0, \Lambda]$ and $k \in [0, \infty)$ independently, claiming relative error $\mathcal{O}((\Lambda\lambda)^{-2})$.
- **Failure Mechanism:** When **both** particles carry the sharp cutoff $\|\vec{p}\| \le \Lambda$ and $\|\vec{q}\| = \|\vec{p}-\vec{k}\| \le \Lambda$, for $\mu = \hat{p}\cdot\hat{k} < 0$ the second cutoff restricts $p \le \Lambda - k|\mu| + \mathcal{O}(k^2/\Lambda)$, removing a boundary shell of thickness $\sim k|\mu|$ near $p = \Lambda$ and producing a **first-order** correction $1 - \frac{2}{\sqrt{\pi}}(\Lambda\lambda)^{-1}$, not $\mathcal{O}((\Lambda\lambda)^{-2})$!
- **Mandatory Audit Test:** Numerically evaluate every UV-cutoff integral at 3 increasing cutoff ratios ($\Lambda\lambda = 20, 40, 80$) by direct quadrature and check whether `1 - exact/leading` scales as $(\Lambda\lambda)^{-1}$ or $(\Lambda\lambda)^{-2}$!

### Trap 17: Collar / Cutoff Perturbation in Linear vs. Quadratic Functionals
- **Pattern:** Multiplying a probe $\delta\phi_\ell(U)$ by a smooth ramp $\chi(U/\eta\ell)$ near $U = 0$ ($\eta \to 0^+$) and stating it leaves "all $U$-weighted integrals unchanged as $\eta \to 0^+$".
- **Failure Mechanism:** True for linear overlaps $\int U (\partial_U(\chi\delta\phi)) h$, **false** for quadratic boost flux $\int_0^{\eta\ell} U (\chi'\delta\phi)^2 dU = \varepsilon_\phi^2 \int_0^1 t\chi'(t)^2 dt$, which is **independent of $\eta$** (and equals $2\times$ the main term for a linear ramp!), vanishing only for a **logarithmic** collar on $[\eta^2\ell, \eta\ell]$ where $\int_{\eta^2}^\eta t(t\ln(1/\eta))^{-2}dt = (\ln(1/\eta))^{-1} \to 0$!

### Trap 18: Marginal-Boundary Remainder Logarithms & Moment Zero-Crossings
- **Pattern:** Writing remainder $\mathcal{O}(\ell^{\min\{2\nu-2, 2\}})$ across $\nu = 2$, or omitting $C_1(\nu) \neq 0$.
- **Failure Mechanism:** At the crossover $\nu = 2$, $\int_{\ell/\ell_0}^1 x^{3-2\nu}dx = \int_{\ell/\ell_0}^1 x^{-1}dx = \ln(\ell_0/\ell)$ adds an extra $\ln(1/\ell)$ factor (and $\int_{\ell/\ell_0}^1 x^{-1}\ln^2 x\,dx \sim \ln^3(\ell_0/\ell)$ rather than $\ln^2$!). Also, oscillatory transfer functions $I_1(x)$ can have sign-changing moments $C_1(\nu_*) = 0$ (e.g. $\nu_* \approx 1.86$), where the leading power vanishes!

### Trap 19: Uncontrolled Subspace Projection & Volume-Divergent Vacuum Leakage
- **Pattern:** Defining $L_{\lambda_0}(x) = P_{\mathrm{ptr}}\widehat{E}_{\lambda_0}(x)P_{\mathrm{ptr}}$ diagonal in a hand-picked basis $\{\Omega_i\}$ and claiming "dynamical pointer selection with zero heating".
- **Failure Mechanism:** Zero heating holds purely because $P_{\mathrm{ptr}}$ was put in by hand; on the full QFT Hilbert space, Reeh–Schlieder vacuum variance $\mathrm{Var}_{\omega_{\mathrm{vac}}}(\widehat{E}_{\lambda_0}(0)) = c_{\mathrm{vac}} > 0$ drives unprojected population leakage $\gamma_E\int_{\|x\|\le R}\|(1-P_{\mathrm{ptr}})\widehat{E}_{\lambda_0}(x)\Omega_i\|^2 d^3x \propto c_{\mathrm{vac}} R^3 \to +\infty$.

---

## Category V — Tensor Algebra, Cross-Toolchain Lean & Structural Hygiene Traps

### Trap 20: Bitensor Pure-Trace Subspace Miscount (`100` vs. `19`)
- **Pattern:** Writing "eliminating all 100 pure-trace ambiguities" for a symmetric bitensor $\Sigma_{abcd}$ in 4D.
- **Failure Mechanism:** Each symmetric index pair $(ab)$ in 4D has $\frac{4\times 5}{2} = 10$ components, so $\Sigma_{abcd}$ has $10 \times 10 = 100$ components total. Fixing 9 null directions in each slot fixes $9 \times 9 = 81$ components; the remaining pure-trace subspace $g_{ab}A_{cd} + B_{ab}g_{cd} + \varphi g_{ab}g_{cd}$ ($g^{cd}A_{cd} = g^{ab}B_{ab} = 0$) has dimension $9 + 9 + 1 = \mathbf{19}$, not $100$!

### Trap 21: Lean 4 Multi-Toolchain Fragility, Stale Variables & Scope Inflation
- **Pattern:**
  1. `have h := congrArg (fun z => ...) h0` followed immediately by `rw [...] at h`: on Lean 4.27 and 4.30 (unlike 4.34.1), `h` retains an unreduced $\beta$-redex `(fun z => ...) lhs = (fun z => ...) rhs`, causing `rw` to fail unless `dsimp only at h` is inserted or `have h : <explicit beta-reduced type> := ...` is written!
  2. Redundant `import Init` at top of file (rejected by grading harnesses that prepend headers) and missing `anc/lean-toolchain`.
  3. Splitting $\sqrt{2}$ vectors over $\mathbb{Z}$ and claiming extension to $\mathbb{R}$ "by $\mathbb{Q}$-linearity" (invalid for irrational components; must formalize over $\mathbb{Z}[\sqrt{2}]$-modules without 4-torsion!).
  4. Stale theorems carrying previous-draft variable names (`dB_ell`, `dK_loc`), or weight-borrowing names (`connes_cocycle_...`, `velocity_bilinear_pole_uncancelled`) for 1-line integer identities (`2 - 2 = 0`).

### Trap 22: Post-Refactor Dead-Weight Theorems & Broken Multi-Section Closure
- **Pattern:** After demoting a flawed quantity (e.g., renaming an integral a "frozen-kernel proxy" and stating it is *not* the physical defect), keeping two-sided bounds, hypotheses, and regime tables for that proxy even though nothing downstream uses them, or leaving a final summary sentence (`Theorem 6(ii)(c)`) that still quotes the old version's negated claim!
- **Mandatory Audit Test:** Draw the dependency graph of all Hypotheses, Lemmas, Propositions, Theorems, and Tables. Flag any node with out-degree 0 that does not support a headline conclusion, and check that all sections compose into one coherent argument.

---

## Category VI — Transverse Regularity, Quantifier Fuzzing, Sign/Circularity & Self-Deception Traps (v4.0)

### Trap 23: Transverse-Horizon & Bulk Regularity Blindness (Intrinsic Smoothness $\neq$ Spacetime Hadamard)
- **Pattern:** Proving that an *intrinsic* horizon component $\langle{:}T_{UU}{:}\rangle_{\omega_1}(U)$ is smooth for $U > 0$ (away from a $U = 0$ singularity) and declaring the state "smooth and Hadamard on $U > 0$" (or marking a "regular patch $U \ge U_0 > 0$").
- **Failure Mechanism:** Hadamard regularity is a **spacetime** property of the two-point function in an open 4D neighborhood. For a horizon unitary built from wavepackets $h_k(qU)$ on $V = 0$, the transverse correlator $\langle\partial_V\phi(x)Q\rangle$ picks up $\ln|V|\int_0^\infty h_k(u)\,du$; unless **all moments** $\int_0^\infty u^n h_k(u)\,du = 0$ vanish (impossible for compactly supported or exponentially decaying horizon packets), $\langle{:}T_{VV}{:}\rangle_{\omega_1}(U, V)$ diverges logarithmically as $\ln(1/|V|)$ along the **entire** future horizon $V = 0$, mixed $\langle\partial_U\phi\,\partial_V\phi\rangle$ diverges too, and a $U = 0$ kink propagates along the **entire** past horizon $U = 0$! Consequently, $\langle T_{ab}\rangle k^a k^b = \infty$ for generic null directions at every horizon point, so Hadamard postulates `(H-Clausius)` cannot be applied to $\omega_1$ on the horizon!
- **Mandatory Audit Test:** Whenever a paper claims a constructed state is smooth/Hadamard on a codimension-1 surface (horizon $V = 0$, Cauchy slice $t = 0$), explicitly compute **transverse** ($T_{VV}$), **mixed** ($T_{UV}$), and **generic null-cone** ($k^U/k^V = r$) stress-energy components approaching the surface from the bulk, AND check all other boundaries (e.g., past horizon $U = 0$).

### Trap 24: One-Sign / Positive-Only Bound & Envelope Testing
- **Pattern:** Proving a universal bound $\mathcal{R}_{\mathrm{mod}}(\ell) \le C(Z_{\max})\ell\|\zeta\|_{L^2}$ "for every real bounded $\zeta$ with $|\zeta| \le Z_{\max}$", then evaluating $C(Z_{\max})$ numerically using an asymmetric factor $(1 - e^{-Z_{\max}})/(2Z_{\max})$ for $a_-(\zeta) = \frac{1 - e^{-\zeta}}{2}$ and testing the bound only on positive spectra $\zeta \ge 0$.
- **Failure Mechanism:** For negative $\zeta \in [-Z_{\max}, 0)$, $|a_-(\zeta)| = \frac{e^{|\zeta|} - 1}{2}$, which is **larger** than $(1 - e^{-Z_{\max}})/(2Z_{\max})|\zeta|$! Evaluating the paper's exact formula on a negative-$\zeta$ annulus ($0.30 \le q\ell \le 1.25$, $\zeta = -0.5$) immediately violates the quoted constant ($1.618 > 0.959$).
- **Mandatory Audit Test:** For **every** claimed inequality constant, `"only"`, or `"iff"` quantifier over a real function space, run **adversarial numerical optimization / fuzzing** (`scipy.optimize` + localized annuli + constant functions + **both signs** $\pm Z_{\max}$) trying actively to **violate** the claimed bound!

### Trap 25: Equation-to-Prose Sign Flip & Crossed-Product Area Misidentification
- **Pattern:** Correctly deriving $\frac{d}{ds}[S_{\mathrm{vN}} - \langle\widehat{\mathcal{A}}_{\mathrm{hor}}\rangle/(4G)] = +\dot{\Delta}_{\mathrm{nonloc}}$, then writing in the very next sentence that setting $\dot{S}_{\mathrm{vN}} = 0$ gives $-\delta\mathcal{A}_{\mathrm{bif}}/(4G) = -\dot{\Delta}_{\mathrm{nonloc}}$ ("which is Law 3").
- **Failure Mechanism:** Two compounded errors: (1) Algebraically, setting $\dot{S}_{\mathrm{vN}} = 0$ gives $-\delta\mathcal{A}_{\mathrm{hor}}/(4G) = +\dot{\Delta}_{\mathrm{nonloc}}$ (the **opposite** sign—making positive coherent energy cause anti-focusing $\delta\mathcal{A} > 0$!); (2) Physically, in Type $\mathrm{II}_\infty$ crossed products (Witten 2022 / CLPW 2023), $\widehat{\mathcal{A}}_{\mathrm{hor}}$ is the **asymptotic/late-time** horizon area $\mathcal{A}_\infty$ linked to $\mathcal{A}_{\mathrm{bif}}$ by the linearized Raychaudhuri constraint $\delta\mathcal{A}_\infty = \delta\mathcal{A}_{\mathrm{bif}} + 4G\dot{\mathcal{K}}$, so $\dot{S}_{\mathrm{vN}} = \delta\mathcal{A}_{\mathrm{bif}}/4G + \dot{\mathcal{K}} + \dot{\Delta}_{\mathrm{nonloc}} = \delta\mathcal{A}_{\mathrm{bif}}/4G + \dot{S}_{\mathrm{ent}}$ reproduces **Law 2**, not Law 3!
- **Mandatory Audit Test:** For **every** prose conclusion drawn from a displayed equation (*"setting $X = 0$ in Eq. (N) reduces to $Y$"*), symbolically solve Eq. (N) in SymPy (`sp.solve`) AND plug in a concrete physical test case ($\dot{\mathcal{K}} = +1$) to check both the sign and physical direction.

### Trap 26: Circular Headline Claims & Undefined Benchmark Terms
- **Pattern:** Claiming in the Abstract and Table caption that *"only Clausius Law 1 gives Einstein focusing across both classes"*, without ever defining `"Einstein focusing"`.
- **Failure Mechanism:** If `"Einstein focusing"` means $-\delta\mathcal{A}_{\mathrm{bif}}/4G = \dot{\mathcal{K}}$, that **is** Law 1 itself, making Row 1 of the comparison table `Law 1 = Law 1` (circular!). Furthermore, attributing the failures of non-vacuum/mixture extensions of Laws 2 and 3 directly to Jacobson (2016) or Dorau–Much (2026) misrepresents their actual scope (vacuum first-order vs. finite-difference coherent states).
- **Mandatory Audit Test:** Extract every key noun phrase and symbol from the Abstract, Theorem statements, and Table headers/cells. Verify each has an explicit mathematical definition before use, verify no headline claim is tautological, and verify that external physical arguments (e.g., classical wave limit, affineness vs. strict convexity) are supplied if a law is rejected.

### Trap 27: Torus Compactification Zero-Mode Omission ($p_\perp = 0$)
- **Pattern:** Compactifying transverse coordinates on $\mathbb{T}^2_{L_\perp}$ and writing $\mathcal{A}(\mathcal{H}_{+,L_\perp}) = \mathcal{A}(\mathcal{W}_{R,L_\perp})$ while saying the $p_\perp = 0$ zero mode is subtracted "if needed".
- **Failure Mechanism:** On $\mathbb{T}^2_{L_\perp}$, the $p_\perp = 0$ sector is a 2D massless scalar field whose purely $V$-dependent left-moving modes never cross $V = 0$! Thus $\mathcal{A}(\mathcal{H}_{+,L_\perp}) = \mathcal{A}(\mathcal{W}_{R,L_\perp})$ holds **only** if the $p_\perp = 0$ sector is excluded by definition.
- **Mandatory Audit Test:** Whenever a field theory is compactified on a torus or compact manifold, check the zero-momentum / harmonic sector explicitly for gauge, IR, or lightfront-completeness obstructions.

### Trap 28: Finite Relative Entropy vs. Infinite Energy Density & Vacuum First-Derivative Drift
- **Pattern:** (a) Dropping a momentum-weighted integrability condition $\int \|p_\perp\||\zeta|^2 < \infty$ after proving $S_{\mathrm{rel}} < \infty$ for $\zeta \in L^2$ ($\nu > 1$), without noticing that total null energy per unit area diverges for $1 < \nu \le 3/2$; or (b) stating that "all three balance laws coincide at $\omega_{\mathrm{vac}}$" as first-derivative statements.
- **Failure Mechanism:** (a) Mode null energy carries an extra factor of $q = \|p_\perp\|$, so $1 < \nu \le 3/2$ gives normal states with finite $S_{\mathrm{rel}}$ but **infinite** null energy density! (b) At $\omega_{\mathrm{vac}}$, $S_{\mathrm{rel}}(\cdot\|\omega_{\mathrm{vac}})$ is at its global minimum $0$, so its first derivative vanishes along **every** smooth curve through $\omega_{\mathrm{vac}}$ (including mixtures with $\dot{\mathcal{K}} \neq 0$); Law 3 does NOT coincide with Laws 1–2 as a first derivative at $\omega_{\mathrm{vac}}$!
- **Mandatory Audit Test:** Independently check finiteness of **both** $S_{\mathrm{rel}}$ and $\langle T_{UU}\rangle$ across every claimed parameter regime, and test first-order coincidence of candidate laws at $\omega_{\mathrm{vac}}$ on both unitary curves and mixtures.

### Trap 29: Lean Integer-vs.-Real Type Gaps & Cocycle Factor Reversal
- **Pattern:** (a) Claiming a Lean lemma proves positivity of $2t^2 + 2t + 1 > 0$ for real $t = e^\zeta$ when the Lean theorem quantifies over `t : Int`; or (b) writing $D(\omega|\omega'_{\mathrm{vac}})_\varsigma D(\omega_1|\omega'_{\mathrm{vac}})_\varsigma^{-1} = u_\varsigma = (D\omega_1 : D\omega_{\mathrm{vac}})_\varsigma$ while citing a Lean group-cancellation lemma.
- **Failure Mechanism:** (a) Integer positivity does not formally prove real positivity (even though true on $\mathbb{R}$, the Lean scope must be stated honestly); (b) $D(\omega|\omega'_{\mathrm{vac}}) D(\omega_1|\omega'_{\mathrm{vac}})^{-1} = (D\omega : D\omega_1)$, not $(D\omega_1 : D\omega_{\mathrm{vac}})$!
- **Mandatory Audit Test:** Inspect every Lean theorem's exact parameter types (`Int`, `Nat`, `ZSqrt2`, vs `Real`) against the prose claim, and verify operator/cocycle ordering explicitly.

### Trap 30: Author-Script Self-Deception & Bundled Audit Drift
- **Pattern:** Bundling an automated `Audit_Report.md` declaring `"0 CRITICAL / 0 MAJOR / 0 MINOR / READY FOR SUBMISSION"` alongside a `verify_*.py` script and `.md` summary claiming `"verifies all 42 numbered equations"`.
- **Failure Mechanism:** Author scripts often hard-code magic target numbers (`assert abs(x - (-1.6867e-3)) < 1e-8`) instead of computing from Definition 1, test only positive parameters, and cover only ~1/3 of the actual numbered equations (e.g. 14 of 48!). Meanwhile, same-session self-audits routinely carry stale table/equation numbers from earlier drafts and unverified integral factors in their own appendices.
- **Mandatory Audit Test:** In a dedicated isolated pass (after Cold-Room specialists finish), execute the author's script, diff its outputs against independent high-precision quadrature, audit its assertions for hard-coded numbers and coverage gaps, and cross-check every equation/table count and claim in companion `.md`/changelog/audit files against the compiled PDF/aux.
