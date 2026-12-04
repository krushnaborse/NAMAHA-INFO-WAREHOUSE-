/* Seller settings form handlers */

(() => {
  const { apiFetch, showToast } = window.NamahaApp;

  document.getElementById("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const store_name = document.getElementById("set-store-name").value.trim();
    const email = document.getElementById("set-email").value.trim();
    try {
      await apiFetch("/api/auth/profile", {
        method: "PUT",
        body: { store_name, email },
      });
      showToast("Store profile updated.", "success");
    } catch (err) {
      showToast(err.message || "Failed to update profile.", "error");
    }
  });

  document.getElementById("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const current_password = document.getElementById("set-cur-pass").value;
    const new_password = document.getElementById("set-new-pass").value;
    const confirm_password = document.getElementById("set-conf-pass").value;

    if (new_password !== confirm_password) {
      showToast("New password and confirmation do not match.", "warning");
      return;
    }

    try {
      await apiFetch("/api/auth/change-password", {
        method: "POST",
        body: { current_password, new_password },
      });
      document.getElementById("password-form").reset();
      showToast("Password updated successfully.", "success");
    } catch (err) {
      showToast(err.message || "Failed to update password.", "error");
    }
  });
})();
