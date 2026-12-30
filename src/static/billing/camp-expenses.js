(() => {
  const dialog = document.getElementById("reject-dialog");
  const form = document.getElementById("reject-form");
  const description = document.getElementById("reject-expense-desc");
  if (!dialog || !form || !description) return;

  document.querySelectorAll("[data-open-reject-dialog]").forEach((button) => {
    button.addEventListener("click", () => {
      description.textContent = `Ausgabe: ${button.dataset.expenseDesc}`;
      form.action = button.dataset.rejectUrl;
      form.elements.rejection_reason.value = "";
      dialog.showModal();
      form.elements.rejection_reason.focus();
    });
  });
})();
