(() => {
  const root = document.documentElement;
  const workerUrl = root.dataset.pwaWorker;
  const workerScope = root.dataset.pwaScope;
  const installDialog = document.querySelector("[data-pwa-install-dialog]");
  const nativeInstallButton = installDialog?.querySelector("[data-pwa-native-install]");
  const installStatus = installDialog?.querySelector("[data-pwa-install-status]");
  const pdfDialog = document.getElementById("global-pdf-dialog");
  const pdfFrame = document.getElementById("global-pdf-iframe");
  const pdfDownload = pdfDialog?.querySelector("[data-pdf-download]");
  const pdfExternalLink = pdfDialog?.querySelector("[data-pdf-open-external]");
  const receiptDialog = document.getElementById("global-receipt-dialog");
  const receiptImage = document.getElementById("global-receipt-image");
  const receiptExternalLink = receiptDialog?.querySelector("[data-receipt-open-external]");
  const receiptFallback = receiptDialog?.querySelector("[data-receipt-preview-fallback]");
  let installPrompt;
  let pdfTrigger;
  let imageTrigger;

  const isIos = () =>
    /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  const isAndroid = () => /Android/.test(navigator.userAgent);

  const isStandalone = () =>
    window.matchMedia("(display-mode: standalone)").matches ||
    window.navigator.standalone === true ||
    document.referrer.startsWith("android-app://");

  const setInstallStatus = (message) => {
    if (installStatus) installStatus.textContent = message;
  };

  const selectPlatformInstructions = () => {
    const platform = isIos() ? "ios" : isAndroid() ? "android" : "desktop";
    installDialog?.querySelectorAll("[data-pwa-install-platform]").forEach((section) => {
      section.hidden = section.dataset.pwaInstallPlatform !== platform;
    });
  };

  const syncInstallControls = (container, installed) => {
    container.querySelectorAll("[data-pwa-install]").forEach((button) => {
      button.hidden = installed;
    });
    container.querySelectorAll("[data-pwa-install-state]").forEach((element) => {
      element.textContent = installed ? "Installiert" : "Noch nicht installiert";
    });
  };

  const updateInstallState = () => {
    const installed = isStandalone();
    root.dataset.pwaInstalled = installed ? "true" : "false";
    syncInstallControls(document, installed);
    if (nativeInstallButton) nativeInstallButton.hidden = installed || !installPrompt;
    window.dispatchEvent(new CustomEvent("pwa:statechange", { detail: { installed } }));
  };

  // Discard stale forms, including open dialogs. An online event alone proves
  // neither permission nor the outcome of an in-flight request.
  const stopOffline = () => {
    const card = document.getElementById("offline-card");
    if (!card) return;
    const main = document.createElement("main");
    main.tabIndex = -1;
    main.id = "main-content";
    const copy = card.content.querySelector("[data-offline-title]");
    const heading = document.createElement("h1");
    heading.id = "offline-title";
    heading.textContent = copy.dataset.offlineTitle;
    copy.prepend(heading);
    main.className = "offline-page";
    main.replaceChildren(card.content);
    document.body.replaceChildren(main);
    document.body.removeAttribute("class");
    document.title = "Offline | CampTower";
    main.focus();
  };
  window.addEventListener("offline", stopOffline);
  window.addEventListener("submit", (event) => {
    if (navigator.onLine || event.target.method !== "post") return;
    event.preventDefault();
    event.stopImmediatePropagation();
    stopOffline();
  }, true);
  if (!navigator.onLine) stopOffline();

  if ("serviceWorker" in navigator && workerUrl && workerScope) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register(workerUrl, { scope: workerScope }).catch(() => {
        setInstallStatus("Die Offline-Funktion konnte nicht vorbereitet werden.");
      });
    });
  }

  selectPlatformInstructions();
  updateInstallState();

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    installPrompt = event;
    setInstallStatus("Die App kann direkt über den Browser installiert werden.");
    updateInstallState();
  });

  document.addEventListener("pwa:controls-added", (event) => {
    syncInstallControls(event.target, isStandalone());
  });

  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-pwa-install]");
    if (!trigger || !installDialog || installDialog.open) return;
    selectPlatformInstructions();
    if (window.kioskDialogs) {
      window.kioskDialogs.open(installDialog, trigger);
      return;
    }
    installDialog.showModal();
    installDialog.querySelector(".pwa-install-dialog__content").scrollTop = 0;
    installDialog.addEventListener("close", () => trigger.focus({ preventScroll: true }), { once: true });
  });

  nativeInstallButton?.addEventListener("click", async () => {
    if (!installPrompt) {
      setInstallStatus("Nutze die Anleitung für dein Gerät.");
      return;
    }

    nativeInstallButton.disabled = true;
    setInstallStatus("Installationsdialog wird geöffnet …");
    try {
      await installPrompt.prompt();
      const choice = installPrompt.userChoice ? await installPrompt.userChoice : null;
      if (choice?.outcome === "dismissed") {
        setInstallStatus("Installation nicht abgeschlossen. Du kannst es erneut versuchen.");
      }
    } catch (_error) {
      setInstallStatus("Der Browser konnte den Installationsdialog nicht öffnen. Nutze die Anleitung unten.");
    } finally {
      installPrompt = undefined;
      nativeInstallButton.disabled = false;
      updateInstallState();
    }
  });

  window.addEventListener("appinstalled", () => {
    installPrompt = undefined;
    setInstallStatus("App installiert.");
    updateInstallState();
    installDialog?.close();
  });

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-pdf-preview]");
    if (
      !link ||
      !pdfDialog ||
      !pdfFrame ||
      event.button !== 0 ||
      event.ctrlKey ||
      event.metaKey ||
      event.shiftKey ||
      event.altKey
    ) return;

    const pdfUrl = new URL(link.href, window.location.href);
    if (pdfUrl.origin !== window.location.origin) return;

    event.preventDefault();
    pdfTrigger = link;
    pdfFrame.src = pdfUrl.href;
    if (pdfExternalLink) pdfExternalLink.href = pdfUrl.href;
    if (pdfDownload) pdfDownload.href = pdfUrl.href;
    pdfDialog.showModal();
  });

  document.addEventListener("click", (event) => {
    const link = event.target.closest('a[data-receipt-preview="image"]');
    if (
      !link ||
      !receiptDialog ||
      !receiptImage ||
      event.button !== 0 ||
      event.ctrlKey ||
      event.metaKey ||
      event.shiftKey ||
      event.altKey
    ) return;

    const imageUrl = new URL(link.href, window.location.href);
    if (imageUrl.origin !== window.location.origin) return;

    event.preventDefault();
    imageTrigger = link;
    receiptImage.alt = link.dataset.receiptAlt || "Belegvorschau";
    receiptImage.hidden = false;
    if (receiptFallback) receiptFallback.hidden = true;
    receiptImage.src = imageUrl.href;
    if (receiptExternalLink) receiptExternalLink.href = imageUrl.href;
    receiptDialog.showModal();
  });

  pdfDialog?.addEventListener("close", () => {
    if (pdfFrame) pdfFrame.src = "about:blank";
    if (pdfExternalLink) pdfExternalLink.href = "#";
    if (pdfDownload) pdfDownload.href = "#";
    const trigger = pdfTrigger;
    pdfTrigger = undefined;
    window.requestAnimationFrame(() => trigger?.focus());
  });

  receiptImage?.addEventListener("error", () => {
    receiptImage.hidden = true;
    if (receiptFallback) receiptFallback.hidden = false;
  });

  receiptDialog?.addEventListener("close", () => {
    receiptImage.hidden = true;
    receiptImage.removeAttribute("src");
    receiptImage.alt = "";
    if (receiptFallback) receiptFallback.hidden = true;
    if (receiptExternalLink) receiptExternalLink.href = "#";
    const trigger = imageTrigger;
    imageTrigger = undefined;
    window.requestAnimationFrame(() => trigger?.focus());
  });
})();
