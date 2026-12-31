import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import "./photoViewer.css";

type Point = { x: number; y: number };
type View = Point & { scale: number };

const FIT: View = { scale: 1, x: 0, y: 0 };
const MAX_ZOOM = 4;
const STEP = Math.SQRT2;

function center(points: Point[]): Point {
  const [first, second = first] = points;
  return { x: (first.x + second.x) / 2, y: (first.y + second.y) / 2 };
}

function distance([first, second]: Point[]): number {
  return second ? Math.hypot(first.x - second.x, first.y - second.y) : 0;
}

export default function PhotoViewer({ src, alt, onClose }: {
  src: string; alt: string; onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const photo = useRef<HTMLImageElement>(null);
  const pointers = useRef(new Map<number, Point>());
  const [view, setView] = useState(FIT);

  function move(previous: Point, next: Point, factor: number) {
    const bounds = stage.current?.getBoundingClientRect();
    const image = photo.current;
    if (!bounds || !image?.naturalWidth || !image.naturalHeight) return;
    const fit = Math.min(bounds.width / image.naturalWidth, bounds.height / image.naturalHeight);

    setView((current) => {
      const scale = Math.max(1, Math.min(MAX_ZOOM, current.scale * factor));
      if (scale === 1) return FIT;

      const ratio = scale / current.scale;
      const horizontal = Math.max(0, (image.naturalWidth * fit * scale - bounds.width) / 2);
      const vertical = Math.max(0, (image.naturalHeight * fit * scale - bounds.height) / 2);
      const x = next.x + (current.x - previous.x) * ratio;
      const y = next.y + (current.y - previous.y) * ratio;
      return {
        scale,
        x: Math.max(-horizontal, Math.min(horizontal, x)),
        y: Math.max(-vertical, Math.min(vertical, y)),
      };
    });
  }

  useEffect(() => {
    const modal = dialog.current;
    const viewport = stage.current;
    if (!modal || !viewport) return;

    function wheel(event: WheelEvent) {
      if (!event.deltaY || !viewport) return;
      event.preventDefault();
      const bounds = viewport.getBoundingClientRect();
      const point = { x: event.clientX - bounds.x - bounds.width / 2, y: event.clientY - bounds.y - bounds.height / 2 };
      move(point, point, event.deltaY < 0 ? 1.15 : 1 / 1.15);
    }

    modal.showModal();
    closeButton.current?.focus({ preventScroll: true });
    viewport.addEventListener("wheel", wheel, { passive: false });
    const observer = new ResizeObserver(() => move(FIT, FIT, 1));
    observer.observe(viewport);
    return () => {
      viewport.removeEventListener("wheel", wheel);
      observer.disconnect();
    };
  }, []);

  function start(event: PointerEvent<HTMLDivElement>) {
    if (event.button !== 0 || pointers.current.size >= 2) return;
    pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function drag(event: PointerEvent<HTMLDivElement>) {
    const tracked = pointers.current;
    if (!tracked.has(event.pointerId)) return;
    const bounds = event.currentTarget.getBoundingClientRect();
    const previous = [...tracked.values()];
    tracked.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const next = [...tracked.values()];
    const origin = { x: bounds.x + bounds.width / 2, y: bounds.y + bounds.height / 2 };
    const before = center(previous);
    const after = center(next);
    const span = distance(previous);
    move(
      { x: before.x - origin.x, y: before.y - origin.y },
      { x: after.x - origin.x, y: after.y - origin.y },
      span > 0 ? distance(next) / span : 1,
    );
  }

  function stop(event: PointerEvent<HTMLDivElement>) {
    pointers.current.delete(event.pointerId);
  }

  function useKeys(event: KeyboardEvent<HTMLDialogElement>) {
    switch (event.key) {
      case "+":
      case "=": move(FIT, FIT, STEP); break;
      case "-": move(FIT, FIT, 1 / STEP); break;
      case "0": setView(FIT); break;
      case "ArrowLeft": move(FIT, { x: 48, y: 0 }, 1); break;
      case "ArrowRight": move(FIT, { x: -48, y: 0 }, 1); break;
      case "ArrowUp": move(FIT, { x: 0, y: 48 }, 1); break;
      case "ArrowDown": move(FIT, { x: 0, y: -48 }, 1); break;
      default: return;
    }
    event.preventDefault();
  }

  return (
    <dialog ref={dialog} className="photo-viewer" aria-label="Visor de fotos" onClose={onClose} onKeyDown={useKeys}
      onClick={(event) => { if (event.target === event.currentTarget) dialog.current?.close(); }}>
      <div className="photo-viewer-content">
        <header className="photo-viewer-controls">
          <div className="photo-viewer-zoom" role="group" aria-label="Zoom">
            <button type="button" aria-label="Alejar" disabled={view.scale === 1} onClick={() => move(FIT, FIT, 1 / STEP)}>−</button>
            <button type="button" aria-label={`Restablecer zoom (actual ${Math.round(view.scale * 100)} %)`}
              disabled={view.scale === 1} onClick={() => setView(FIT)}>
              {Math.round(view.scale * 100)} %
            </button>
            <button type="button" aria-label="Acercar" disabled={view.scale === MAX_ZOOM} onClick={() => move(FIT, FIT, STEP)}>+</button>
          </div>
          <button ref={closeButton} type="button" aria-label="Cerrar visor" onClick={() => dialog.current?.close()}>×</button>
        </header>
        <div ref={stage} className="photo-viewer-stage" data-zoomed={view.scale > 1}
          tabIndex={0} role="group" aria-label="Foto. Usá las flechas para moverla cuando esté ampliada."
          onPointerDown={start} onPointerMove={drag} onPointerUp={stop}
          onPointerCancel={stop} onLostPointerCapture={stop}
          onDoubleClick={() => { if (view.scale > 1) setView(FIT); else move(FIT, FIT, 2); }}>
          <img ref={photo} src={src} alt={alt} draggable={false}
            style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }} />
        </div>
      </div>
    </dialog>
  );
}
