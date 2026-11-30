import { useEffect, useState } from "react";
import { ClaimPage } from "./ClaimPage";
import { Instructions } from "./Instructions";
import { Queue } from "./Queue";

function useHash() {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", update);
    return () => {
      window.removeEventListener("hashchange", update);
    };
  }, []);
  return hash;
}

function Page({ hash }: Readonly<{ hash: string }>) {
  const claimId = /^#\/claims\/(.+)$/u.exec(hash)?.[1];
  if (claimId) return <ClaimPage key={claimId} claimId={claimId} />;
  if (hash === "#/instructies") return <Instructions />;
  return <Queue />;
}

export function App() {
  const hash = useHash();
  return (
    <>
      <header className="top">
        <a className="brand" href="#/">
          UnderCover <em>Claims</em>
        </a>
        <nav>
          <a href="#/">Wachtrij</a>
          <a href="#/instructies">Instructies</a>
        </nav>
      </header>
      <main>
        <Page hash={hash} />
      </main>
    </>
  );
}
