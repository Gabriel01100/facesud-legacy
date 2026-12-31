const icons = {
  atras: "M19 12H5 M11 6l-6 6 6 6",
  emoji: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z M8.5 10h.01 M15.5 10h.01 M8 14a4.5 4.5 0 0 0 8 0",
  cerrar: "M6 6l12 12 M18 6 6 18",
  compactar: "M3 5h18v14H3z M12 11h6v5h-6z",
  desplegar: "M6 9l6 6 6-6",
  derecha: "M9 6l6 6-6 6",
  calendario: "M4 6h16v15H4z M8 3v6 M16 3v6 M4 11h16",
  guardar: "M6 4h12v17l-6-4-6 4z",
  compartir: "M8 11l8-5 M8 13l8 5 M8 12a3 3 0 1 0-6 0 3 3 0 0 0 6 0z M22 4a3 3 0 1 0-6 0 3 3 0 0 0 6 0z M22 20a3 3 0 1 0-6 0 3 3 0 0 0 6 0z",
  foto: "M3 5h18v14H3z M3 16l5-4 4 3 3-2 6 4 M16 9h.01",
  reproducir: "M8 5l12 7-12 7z",
  pausa: "M8 5v14 M16 5v14",
  "mas-opciones": "M5 12h.01 M12 12h.01 M19 12h.01",
  microfono: "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0z M5 11v1a7 7 0 0 0 14 0v-1 M12 19v3 M9 22h6",
  video: "M3 6h12v12H3z M15 10l6-4v12l-6-4",
  corazon: "M20 5a5 5 0 0 0-7 0l-1 1-1-1a5 5 0 0 0-7 7l8 8 8-8a5 5 0 0 0 0-7z",
  candado: "M6 10h12v10H6z M8 10V7a4 4 0 1 1 8 0v3 M12 14v2",
  escribir: "M4 16l11-11 4 4L8 20H4z M13 7l4 4",
  "abrir-pestana": "M13 5h6v6 M19 5l-8 8 M17 13v5a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1h5",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  amistades: "M3 21v-2a4 4 0 0 1 4-4h5a4 4 0 0 1 4 4v2 M13 8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0z M19 8v6 M16 11h6",
  "nota-rapida": "M5 3h14v18H5z M8 8h8 M8 12h8 M8 16h5",
  notificaciones: "M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21a2 2 0 0 0 4 0",
  inicio: "M3 10 12 3l9 7v10H3z M9 20v-7h6v7",
  mensajes: "M8 18l-5 3 1.5-5A4 4 0 0 1 3 13V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v7a4 4 0 0 1-4 4z",
  comunidad: "M12 2v6 M9.5 4.5h5 M3 21v-6l4-2v-2l5-3 5 3v2l4 2v6z M10 21v-4a2 2 0 0 1 4 0v4",
  informacion: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0z M12 11v6 M12 7h.01",
  personas: "M15.5 15.5 21 21 M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0z",
  espiritualidad: "M4 20l11-11 M7 17c-4-4-2-9 2-11 3-2 7-1 11-3-1 4 0 8-2 11-2 4-7 6-11 3z",
  "mi-estudio": "M12 5v15 M3 4h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5v15h-5a4 4 0 0 0-4 2 4 4 0 0 0-4-2H3z",
  "mi-perfil": "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2 M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0z",
  configuracion: "M4 6h4 M12 6h8 M4 12h10 M18 12h2 M4 18h2 M10 18h10 M12 6a2 2 0 1 1-4 0 2 2 0 0 1 4 0z M18 12a2 2 0 1 1-4 0 2 2 0 0 1 4 0z M10 18a2 2 0 1 1-4 0 2 2 0 0 1 4 0z",
  seguridad: "M12 22s7-3 7-9V5l-7-3-7 3v8c0 6 7 9 7 9z M9 12l2 2 4-4",
};

export default function NavIcon({ name }: { name: keyof typeof icons }) {
  return <svg className="workspace-nav-icon" width="19" height="19" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={icons[name]} />
  </svg>;
}
