  document.querySelector(".page-edges").addEventListener("click", event => {
    const button = event.target.closest("button[data-edge]");
    if (!button) return;
    window.scrollTo({
      top: button.dataset.edge === "top" ? 0 : document.scrollingElement.scrollHeight,
      behavior: "instant"
    });
  });
