import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { getProfiles } from '../api';
import type { FamilyMemberSummary } from '../types/api';

interface ProfileContextValue {
  profiles: FamilyMemberSummary[];
  activeMemberId: string;
  activeMember: FamilyMemberSummary | null;
  loading: boolean;
  setActiveMemberId: (id: string) => void;
  refreshProfiles: (preferredId?: string) => Promise<void>;
}

const ProfileContext = createContext<ProfileContextValue>({
  profiles: [],
  activeMemberId: '',
  activeMember: null,
  loading: false,
  setActiveMemberId: () => undefined,
  refreshProfiles: async () => undefined,
});

export function ProfileProvider({ children }: { children: ReactNode }) {
  const [profiles, setProfiles] = useState<FamilyMemberSummary[]>([]);
  const [activeMemberId, setActiveMemberId] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);

  const refreshProfiles = useCallback(async (preferredId?: string) => {
    setLoading(true);
    try {
      const data = await getProfiles();
      const list = data.profiles || [];
      setProfiles(list);
      setActiveMemberId((current) => {
        if (preferredId && list.some((p) => p.member_id === preferredId)) {
          return preferredId;
        }
        if (current && list.some((p) => p.member_id === current)) {
          return current;
        }
        return list[0]?.member_id ?? '';
      });
    } catch {
      // Backend might be temporarily offline; keep current selection
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshProfiles();
  }, [refreshProfiles]);

  const activeMember = profiles.find((p) => p.member_id === activeMemberId) ?? null;

  return (
    <ProfileContext.Provider
      value={{
        profiles,
        activeMemberId,
        activeMember,
        loading,
        setActiveMemberId,
        refreshProfiles,
      }}
    >
      {children}
    </ProfileContext.Provider>
  );
}

export function useProfiles(): ProfileContextValue {
  return useContext(ProfileContext);
}
