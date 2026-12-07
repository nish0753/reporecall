import { createClient, type Session } from "@supabase/supabase-js";
import { Loader2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import App from "../App";
import { createCloudSource } from "../data/cloud";
import { DataContext } from "../data/source";
import { ConnectAIModal } from "./ConnectAIModal";
import { SignIn } from "./SignIn";

export interface CloudConfig {
  supabaseUrl: string;
  supabaseAnonKey: string;
  mcpUrl: string;
}

/** Cloud mode: Supabase Auth gate, then the same viewer over the cloud data source. */
export function CloudApp({ config }: { config: CloudConfig }) {
  const client = useMemo(() => createClient(config.supabaseUrl, config.supabaseAnonKey), [config]);
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [connectOpen, setConnectOpen] = useState(false);

  useEffect(() => {
    void client.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = client.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => data.subscription.unsubscribe();
  }, [client]);

  const userId = session?.user.id;
  const source = useMemo(() => (userId ? createCloudSource(client, userId) : null), [client, userId]);

  if (session === undefined) {
    return (
      <div className="flex h-full items-center justify-center text-muted">
        <Loader2 className="h-5 w-5 animate-spin" />
      </div>
    );
  }
  if (!session || !source) return <SignIn client={client} />;

  return (
    <DataContext.Provider value={source}>
      <App
        key={session.user.id}
        account={{
          email: session.user.email ?? "",
          onConnectAI: () => setConnectOpen(true),
          onSignOut: () => void client.auth.signOut(),
        }}
      />
      {connectOpen && (
        <ConnectAIModal client={client} mcpUrl={config.mcpUrl} onClose={() => setConnectOpen(false)} />
      )}
    </DataContext.Provider>
  );
}
