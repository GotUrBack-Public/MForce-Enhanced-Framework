/* MForce Enhanced Framework — Firebase Authentication.
   Handles account creation and sign-in with Google, email/password and phone.
   Firebase web config is public by design; access is enforced by Firebase
   Authentication and the project's security rules, not by hiding this file.

   Privacy: signing in sends the e-mail address and password, the phone number
   (with a reCAPTCHA check) or the Google identity to Firebase Authentication
   (Google). The Firebase Analytics SDK is not loaded; see
   web/html/datenschutz.html and DSGVO/DATENFLUESSE.md.

   Firebase is loaded lazily via dynamic import so the auth module (modal UI
   + openAuthModal) always works, even if the Firebase CDN is unreachable.

   Public API for the other scripts (window.auth):
     currentUser  Firebase user or null
     ready        true once the first auth state is known (or Firebase failed)
     available    true when Firebase loaded, false when it could not be loaded
     signOut()    signs out of Firebase; resolves when done
   Every state change is also dispatched as a "mforce:auth" event on document
   with event.detail = { user, available }.
   */

const FIREBASE_VERSION = "13.4.0";
const FIREBASE_APP_URL = `https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}/firebase-app.js`;
const FIREBASE_AUTH_URL = `https://www.gstatic.com/firebasejs/${FIREBASE_VERSION}/firebase-auth.js`;

const firebaseConfig = {
  apiKey: "AIzaSyBXduyoX9jmwl7Whkyh2R2El-sU9SYh8Og",
  authDomain: "mforce-enhanced-framework.firebaseapp.com",
  projectId: "mforce-enhanced-framework",
  storageBucket: "mforce-enhanced-framework.firebasestorage.app",
  messagingSenderId: "318714486332",
  appId: "1:318714486332:web:134d3b6763f0c619bead39",
  measurementId: "G-7J0X46Z40T",
};

/* ---- friendly error messages (keys are Firebase Auth error codes) ---- */
const MESSAGES = {
  "auth/invalid-credential": "Email or password is incorrect.",
  "auth/wrong-password": "Email or password is incorrect.",
  "auth/user-not-found": "Email or password is incorrect.",
  "auth/user-disabled": "This account has been disabled.",
  "auth/email-already-in-use": "An account with this email already exists.",
  "auth/weak-password": "Password must be at least 6 characters.",
  "auth/invalid-email": "Enter a valid email address.",
  "auth/missing-email": "Enter your email address.",
  "auth/missing-password": "Enter your password.",
  "auth/popup-closed-by-user": "Sign-in window was closed.",
  "auth/cancelled-popup-request": "Sign-in was cancelled.",
  "auth/popup-blocked": "The sign-in window was blocked by the browser. Allow pop-ups and try again.",
  "auth/operation-not-allowed": "This sign-in method is not enabled.",
  "auth/unauthorized-domain": "Sign-in is not available on this domain.",
  "auth/too-many-requests": "Too many attempts. Please try again later.",
  "auth/invalid-verification-code": "That verification code is not valid.",
  "auth/missing-verification-code": "Enter the verification code.",
  "auth/invalid-phone-number": "Enter a valid phone number with country code.",
  "auth/captcha-check-failed": "The reCAPTCHA check failed. Please try again.",
  "auth/quota-exceeded": "SMS limit reached. Try again later.",
  "auth/network-request-failed": "Network error. Check your connection.",
};
const UNAVAILABLE = "The sign-in service could not be loaded. Check your connection or content blocker and try again.";
const messageFor = (error) => MESSAGES[error?.code] || error?.message || "Something went wrong. Please try again.";

/* ---- lazy firebase module (set when successfully imported) ---- */
let firebase = null;
let firebaseAuth = null;
let authModule = null;
let loading = null;

function loadFirebase() {
  if (firebase) return Promise.resolve(firebase);
  if (!loading) {
    loading = Promise.all([import(FIREBASE_APP_URL), import(FIREBASE_AUTH_URL)])
      .then(([appModule, authMod]) => {
        authModule = authMod;
        const app = appModule.initializeApp(firebaseConfig);
        firebaseAuth = authMod.getAuth(app);
        firebase = { app, auth: firebaseAuth };
        watchAuthState();
        return firebase;
      })
      .catch((error) => {
        loading = null; // allow a later retry, e.g. after the connection is back
        throw Object.assign(new Error(UNAVAILABLE), { cause: error });
      });
  }
  return loading;
}

/* ---- shared auth state ---- */
window.auth = {
  currentUser: null,
  ready: false,
  available: null,
  async signOut() {
    await loadFirebase();
    await authModule.signOut(firebaseAuth);
  },
};

function publish(user) {
  window.auth.currentUser = user || null;
  window.auth.ready = true;
  document.dispatchEvent(new CustomEvent("mforce:auth", {
    detail: { user: window.auth.currentUser, available: window.auth.available },
  }));
}

/* ---- build the modal + account menu once (always runs) ---- */
const overlay = document.createElement("div");
overlay.className = "auth-overlay";
overlay.setAttribute("role", "dialog");
overlay.setAttribute("aria-modal", "true");
overlay.setAttribute("aria-label", "Account access");
overlay.innerHTML = `
  <div class="auth-modal">
    <button class="auth-close" type="button" aria-label="Close">&times;</button>
    <div class="auth-head">
      <span class="brand-mark" aria-hidden="true">MF</span>
      <div>
        <h2 data-auth-title>Sign in</h2>
        <p data-auth-sub>Access your MForce account.</p>
      </div>
    </div>
    <div class="auth-tabs" data-auth-tabs>
      <button type="button" data-tab="signin" class="active">Sign in</button>
      <button type="button" data-tab="signup">Create account</button>
    </div>
    <button class="auth-google" type="button" data-google>
      <svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/><path fill="#FBBC05" d="M10.53 28.59A14.4 14.4 0 0 1 9.75 24c0-1.6.27-3.14.76-4.59l-7.98-6.19A23.9 23.9 0 0 0 0 24c0 3.87.93 7.53 2.56 10.78l7.97-6.19z"/><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.9-5.8l-7.73-6c-2.15 1.45-4.92 2.3-8.17 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>
      Continue with Google
    </button>
    <div class="auth-divider"><span>or</span></div>
    <form data-auth-form novalidate>
      <div class="auth-field" data-name-field hidden>
        <label for="auth-name">Name</label>
        <input id="auth-name" type="text" autocomplete="name" placeholder="Ada Lovelace">
      </div>
      <div class="auth-field">
        <label for="auth-email">Email</label>
        <input id="auth-email" type="email" autocomplete="email" placeholder="you@example.com" required>
      </div>
      <div class="auth-field" data-password-field>
        <label for="auth-password">Password</label>
        <input id="auth-password" type="password" autocomplete="current-password" placeholder="••••••••" required>
      </div>
      <button class="auth-submit" type="submit" data-auth-submit>Sign in</button>
    </form>
    <button class="auth-link" type="button" data-reset>Forgot password?</button>
    <div class="auth-divider"><span>or</span></div>
    <button class="auth-link auth-phone-toggle" type="button" data-phone-toggle>Sign in with phone</button>
    <div class="auth-phone-panel" data-phone-panel hidden>
      <div class="auth-field auth-phone-row" style="margin-top:14px">
        <input id="auth-phone" type="tel" autocomplete="tel" placeholder="+1 555 000 0000" aria-label="Phone number">
        <button class="auth-submit" type="button" data-phone-send>Send code</button>
      </div>
      <div class="auth-field auth-phone-code" data-phone-code hidden>
        <label for="auth-code">Verification code</label>
        <input id="auth-code" type="text" inputmode="numeric" autocomplete="one-time-code" placeholder="123456">
        <button class="auth-submit" type="button" data-phone-confirm style="margin-top:10px">Verify &amp; sign in</button>
      </div>
      <div id="recaptcha-container"></div>
    </div>
    <p class="auth-notice">Sign-in is processed by Firebase Authentication (Google). <a href="datenschutz.html#firebase">Privacy details</a></p>
    <p class="auth-error" data-auth-error role="alert"></p>
  </div>`;
document.body.appendChild(overlay);

const menu = document.createElement("div");
menu.className = "acct-menu";
menu.innerHTML = `
  <div class="acct-menu-head"><strong data-menu-name></strong><span data-menu-email></span></div>
  <a href="konto.html" data-menu-account>My account</a>
  <button type="button" data-signout class="danger">Sign out</button>`;
document.body.appendChild(menu);

/* ---- element refs ---- */
const $ = (sel) => overlay.querySelector(sel);
const $menu = (sel) => menu.querySelector(sel);
const titleEl = $("[data-auth-title]");
const subEl = $("[data-auth-sub]");
const tabsEl = $("[data-auth-tabs]");
const form = $("[data-auth-form]");
const nameField = $("[data-name-field]");
const nameInput = $("#auth-name");
const emailInput = $("#auth-email");
const passwordField = $("[data-password-field]");
const passwordInput = $("#auth-password");
const submitBtn = $("[data-auth-submit]");
const resetBtn = $("[data-reset]");
const errorEl = $("[data-auth-error]");
const phonePanel = $("[data-phone-panel]");
const phoneCode = $("[data-phone-code]");
const phoneInput = $("#auth-phone");
const codeInput = $("#auth-code");
const menuName = $menu("[data-menu-name]");
const menuEmail = $menu("[data-menu-email]");
const signOutBtn = $menu("[data-signout]");

let mode = "signin"; // signin | signup | reset
let recaptchaVerifier = null;
let confirmationResult = null;

function showError(error) {
  errorEl.textContent = messageFor(error);
  errorEl.classList.add("show");
}
function clearError() {
  errorEl.textContent = "";
  errorEl.classList.remove("show");
}

function render() {
  clearError();
  const isSignup = mode === "signup";
  const isReset = mode === "reset";
  titleEl.textContent = isReset ? "Reset password" : isSignup ? "Create account" : "Sign in";
  subEl.textContent = isReset
    ? "We'll email you a reset link."
    : isSignup
    ? "Start using MForce today."
    : "Access your MForce account.";
  tabsEl.style.display = isReset ? "none" : "flex";
  tabsEl.querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.tab === (isSignup ? "signup" : "signin")));
  nameField.hidden = !isSignup;
  nameInput.required = isSignup;
  passwordField.hidden = isReset;
  passwordInput.required = !isReset;
  passwordInput.autocomplete = isSignup ? "new-password" : "current-password";
  submitBtn.textContent = isReset ? "Send reset link" : isSignup ? "Create account" : "Sign in";
  resetBtn.textContent = isReset ? "Back to sign in" : "Forgot password?";
}

function openModal() {
  menu.classList.remove("open");
  render();
  overlay.classList.add("open");
  document.body.style.overflow = "hidden";
  if (window.auth.available === false) showError({ message: UNAVAILABLE });
  setTimeout(() => emailInput.focus(), 60);
}
function closeModal() {
  overlay.classList.remove("open");
  document.body.style.overflow = "";
  clearError();
}

/* ---- account menu ---- */
function toggleMenu(anchor) {
  const open = menu.classList.toggle("open");
  if (open && anchor) {
    const rect = anchor.getBoundingClientRect();
    menu.style.top = `${rect.bottom + 8}px`;
    menu.style.right = `${Math.max(16, window.innerWidth - rect.right)}px`;
  }
}

// Exposed for site.js (which owns the account button click handler).
window.openAuthModal = openModal;
window.toggleMenu = toggleMenu;

overlay.addEventListener("click", (e) => {
  if (e.target === overlay) closeModal();
});
$(".auth-close").addEventListener("click", closeModal);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeModal(); menu.classList.remove("open"); }
});

tabsEl.querySelectorAll("button").forEach((b) =>
  b.addEventListener("click", () => { mode = b.dataset.tab; render(); }));

resetBtn.addEventListener("click", () => {
  mode = mode === "reset" ? "signin" : "reset";
  render();
});

$("[data-phone-toggle]").addEventListener("click", () => {
  phonePanel.hidden = !phonePanel.hidden;
  if (!phonePanel.hidden) phoneInput.focus();
});

/* ---- Google ---- */
$("[data-google]").addEventListener("click", async () => {
  clearError();
  submitBtn.disabled = true;
  try {
    const f = await loadFirebase();
    await authModule.signInWithPopup(f.auth, new authModule.GoogleAuthProvider());
    closeModal();
  } catch (error) {
    showError(error);
  } finally {
    submitBtn.disabled = false;
  }
});

/* ---- simple success banner for auth feedback ---- */
const successBanner = document.createElement("div");
successBanner.className = "auth-success-banner";
successBanner.setAttribute("role", "status");
successBanner.style.cssText = "position:fixed;top:calc(var(--header-h) + 10px);left:50%;transform:translateX(-50%);z-index:350;padding:12px 20px;border-radius:8px;background:var(--panel);border:1px solid var(--line);color:var(--ink);font-size:13px;box-shadow:var(--shadow-sm);opacity:0;pointer-events:none;transition:opacity .25s;";
document.body.appendChild(successBanner);

function showAuthSuccess(message) {
  successBanner.textContent = message;
  successBanner.style.opacity = "1";
  successBanner.style.pointerEvents = "auto";
  setTimeout(() => { successBanner.style.opacity = "0"; }, 4500);
}

/* ---- email / password ---- */
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearError();
  const email = emailInput.value.trim();
  const password = passwordInput.value;
  submitBtn.disabled = true;
  try {
    await loadFirebase();
    if (mode === "reset") {
      await authModule.sendPasswordResetEmail(firebaseAuth, email);
      showAuthSuccess("If an account exists for this address, a password reset e-mail is on its way.");
      mode = "signin";
      closeModal();
      return;
    }
    if (mode === "signup") {
      const name = nameInput.value.trim();
      const cred = await authModule.createUserWithEmailAndPassword(firebaseAuth, email, password);
      if (name) {
        await authModule.updateProfile(cred.user, { displayName: name });
        applyUser(firebaseAuth.currentUser || cred.user);
      }
      await authModule.sendEmailVerification(cred.user).catch(() => {});
      showAuthSuccess("Account created and signed in. A verification e-mail has been sent to your address.");
      closeModal();
      return;
    }
    await authModule.signInWithEmailAndPassword(firebaseAuth, email, password);
    closeModal();
  } catch (error) {
    showError(error);
  } finally {
    submitBtn.disabled = false;
  }
});

/* ---- phone ---- */
$("[data-phone-send]").addEventListener("click", async () => {
  clearError();
  const phone = phoneInput.value.trim();
  if (!phone) return showError({ message: "Enter your phone number with country code." });
  const sendBtn = $("[data-phone-send]");
  sendBtn.disabled = true;
  try {
    await loadFirebase();
    if (!recaptchaVerifier) {
      recaptchaVerifier = new authModule.RecaptchaVerifier(firebaseAuth, "recaptcha-container", { size: "normal" });
    }
    confirmationResult = await authModule.signInWithPhoneNumber(firebaseAuth, phone, recaptchaVerifier);
    phoneCode.hidden = false;
    codeInput.focus();
  } catch (error) {
    if (recaptchaVerifier) { recaptchaVerifier.clear(); recaptchaVerifier = null; }
    showError(error);
  } finally {
    sendBtn.disabled = false;
  }
});

$("[data-phone-confirm]").addEventListener("click", async () => {
  clearError();
  if (!confirmationResult) return showError({ message: "Request a code first." });
  const code = codeInput.value.trim();
  try {
    await confirmationResult.confirm(code);
    closeModal();
  } catch (error) {
    showError(error);
  }
});

document.addEventListener("click", (e) => {
  if (!menu.contains(e.target) && !e.target.closest("[data-auth-toggle]")) {
    menu.classList.remove("open");
  }
});
signOutBtn.addEventListener("click", async () => {
  signOutBtn.disabled = true;
  try {
    await window.auth.signOut();
  } catch (error) {
    showAuthSuccess(messageFor(error));
  } finally {
    signOutBtn.disabled = false;
    menu.classList.remove("open");
  }
});

/* ---- auth state → account button ---- */
function initials(name) {
  const parts = (name || "").trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "•";
  return (parts[0][0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
}

function renderAccountButtons(user) {
  document.querySelectorAll(".account-btn[data-auth-toggle]").forEach((btn) => {
    if (user) {
      const name = user.displayName || user.email || user.phoneNumber || "Account";
      btn.innerHTML = `<span class="acct-avatar" aria-hidden="true"></span><span class="acct-name"></span><span class="acct-caret" aria-hidden="true">&#9662;</span>`;
      btn.querySelector(".acct-avatar").textContent = initials(user.displayName || user.email);
      btn.querySelector(".acct-name").textContent = String(name).split(" ")[0];
      btn.setAttribute("aria-label", "Account menu");
      btn.setAttribute("aria-haspopup", "menu");
    } else {
      btn.textContent = "Sign in";
      btn.setAttribute("aria-label", "Sign in");
      btn.removeAttribute("aria-haspopup");
    }
  });
  menuName.textContent = user ? user.displayName || "Your account" : "";
  menuEmail.textContent = user ? user.email || user.phoneNumber || "" : "";
  if (!user) menu.classList.remove("open");
}

function applyUser(user) {
  renderAccountButtons(user);
  publish(user);
}

/* Called once, when the Firebase modules have loaded (also after a retry). */
function watchAuthState() {
  window.auth.available = true;
  authModule.onAuthStateChanged(firebaseAuth, applyUser);
}

loadFirebase().catch(() => {
  /* Firebase unavailable: tell the pages right away instead of leaving them waiting. */
  if (firebase) return;
  window.auth.available = false;
  applyUser(null);
});
