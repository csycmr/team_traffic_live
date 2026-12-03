  document.getElementById("openNewsroom")
    .addEventListener("click", () => {
      sessionStorage.setItem(
        "briefingScrollY",
        String(window.scrollY)
      );
    });

  window.addEventListener("load", () => {
    if (sessionStorage.getItem("restoreBriefing") !== "1") {
      return;
    }

    sessionStorage.removeItem("restoreBriefing");

    const position = Number(
      sessionStorage.getItem("briefingScrollY") || 0
    );

    requestAnimationFrame(() => {
      window.scrollTo(0, position);
    });
  });
