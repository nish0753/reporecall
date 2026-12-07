import { createClient, type UserSchema } from "@insforge/sdk";
import { Loader2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import App from "../App";
import { createCloudSource } from "../data/cloud";
import { DataContext } from "../data/source";
import { ConnectAIModal } from "./ConnectAIModal";
import type { CloudConfigShape } from "../lib/cloudConfig";
import { SignIn } from "./SignIn";

export type CloudConfig = CloudConfigShape;

/** Cloud mode: InsForge auth gate (account first), then the viewer over the cloud data source. */
export function CloudApp({ config }: { config: CloudConfig }) {
  const client = useMemo(
    () => createClient({ baseUrl: config.insforgeUrl, anonKey: config.insforgeAnonKey }),
    [config],
  );
  const [user, setUser] = useState<UserSchema | null | undefined>(undefined);
  const [connectOpen, setConnectOpen] = useState(false);

  const refresh = useCallback(async () => {
    const { data } = await client.auth.getCurrentUser();
    setUser(data.user ?? null);
  }, [client]);

  useEffect(() => {
    void refresh();
    return client.auth.onAuthStateChange(() => void refresh());
  }, [client, refresh]);

  const userId = user?.id;
  const source = useMemo(() => (userId ? createCloudSource(client, userId) : null), [client, userId]);

  if (user === undefined) {
    return (
      <div className="flex h-full items-center justify-center text-muted">
        <Loader2 className="h-5 w-5 animate-spin" />
      </div>
    );
  }
  if (!user || !source) return <SignIn client={client} onSignedIn={() => void refresh()} />;

  return (
    <DataContext.Provider value={source}>
      <App
        key={user.id}
        account={{
          email: user.email ?? "",
          onConnectAI: () => setConnectOpen(true),
          onSignOut: () => void client.auth.signOut().then(() => setUser(null)),
        }}
      />
      {connectOpen && (
        <ConnectAIModal client={client} mcpUrl={config.mcpUrl} onClose={() => setConnectOpen(false)} />
      )}
    </DataContext.Provider>
  );
}
