// Crisp scalable Staunton-inspired SVG chess pieces (0..45 viewBox)
(() => {
  function pieceColors(isWhite) {
    return isWhite
      ? { fill: "#fffaf0", stroke: "#1b1f27", detail: "#1b1f27" }
      : { fill: "#232833", stroke: "#0e1116", detail: "#e6edf7" };
  }

  function buildPieceSvg(pieceChar) {
    const isWhite = pieceChar === pieceChar.toUpperCase();
    const kind = pieceChar.toLowerCase();
    const { fill, stroke, detail } = pieceColors(isWhite);

    let body = "";
    switch (kind) {
      case "p":
        body = `
          <circle cx="22.5" cy="14" r="5" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
          <path d="M17 20 C17 23, 14 27, 13 33 L32 33 C31 27, 28 23, 28 20 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <rect x="10.5" y="33" width="24" height="5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
        `;
        break;

      case "r":
        body = `
          <path d="M12 10 L16 10 L16 14 L20 14 L20 10 L25 10 L25 14 L29 14 L29 10 L33 10 L33 18 L12 18 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <path d="M15 18 L14 33 L31 33 L30 18 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <rect x="10" y="33" width="25" height="5.5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
          <line x1="15" y1="21.5" x2="30" y2="21.5" stroke="${detail}" stroke-width="1.2" opacity="0.65"/>
        `;
        break;

      case "n":
        body = `
          <path d="M14 33 C14 24, 17 19, 19 16 C17 16, 13 18, 11 16 C10 14, 14 10, 19 9 L21 6.5 L24 9 C30 10, 34 16, 33 26 L31 33 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <circle cx="17.5" cy="13.5" r="1.2" fill="${detail}"/>
          <path d="M23 13 C27 16, 28 22, 27 29" fill="none" stroke="${detail}" stroke-width="1.3" opacity="0.65"/>
          <rect x="10.5" y="33" width="24" height="5.5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
        `;
        break;

      case "b":
        body = `
          <circle cx="22.5" cy="8.5" r="2.5" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>
          <path d="M22.5 11 C15 16, 14 25, 16 32 L29 32 C31 25, 30 16, 22.5 11 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <line x1="19" y1="18" x2="26" y2="24" stroke="${detail}" stroke-width="1.6" stroke-linecap="round"/>
          <line x1="22.5" y1="17" x2="22.5" y2="25" stroke="${detail}" stroke-width="1.6" stroke-linecap="round"/>
          <rect x="10.5" y="32.5" width="24" height="5.5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
        `;
        break;

      case "q":
        body = `
          <circle cx="9.5" cy="14" r="2.2" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
          <circle cx="16" cy="10.5" r="2.2" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
          <circle cx="22.5" cy="9" r="2.4" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
          <circle cx="29" cy="10.5" r="2.2" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
          <circle cx="35.5" cy="14" r="2.2" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
          <path d="M10.5 16 L15 26 L16.5 13 L21 25 L22.5 11.5 L24 25 L28.5 13 L30 26 L34.5 16 L31.5 32.5 L13.5 32.5 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <rect x="10" y="32.5" width="25" height="5.5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
          <line x1="14" y1="29" x2="31" y2="29" stroke="${detail}" stroke-width="1.3" opacity="0.65"/>
        `;
        break;

      case "k":
        body = `
          <line x1="22.5" y1="5.5" x2="22.5" y2="12.5" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round"/>
          <line x1="19" y1="8.5" x2="26" y2="8.5" stroke="${stroke}" stroke-width="2.2" stroke-linecap="round"/>
          <path d="M12.5 22 C10 15, 16 12, 22.5 16 C29 12, 35 15, 32.5 22 L30.5 32.5 L14.5 32.5 Z" fill="${fill}" stroke="${stroke}" stroke-width="1.8" stroke-linejoin="round"/>
          <path d="M16 25 C19.5 22.5, 25.5 22.5, 29 25" fill="none" stroke="${detail}" stroke-width="1.4"/>
          <rect x="10" y="32.5" width="25" height="5.5" rx="2" fill="${fill}" stroke="${stroke}" stroke-width="1.8"/>
        `;
        break;
    }

    return `<svg viewBox="0 0 45 45" aria-hidden="true">${body}</svg>`;
  }

  window.ChessPieces = {
    getSvg: buildPieceSvg,
  };
})();
