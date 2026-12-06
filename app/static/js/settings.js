/* Seller settings form handlers */

(() => {
  const { apiFetch, showToast } = window.NamahaApp;

  const profileForm = document.getElementById("profile-form");
  if (profileForm) {
    profileForm.addEventListener("submit", async (e) => {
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
  }
})();
