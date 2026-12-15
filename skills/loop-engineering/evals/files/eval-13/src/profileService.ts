export interface Profile {
  id: string;
  name: string;
}

export interface ProfileApi {
  get(id: string): Promise<Profile>;
}

export async function loadProfile(api: ProfileApi, id: string): Promise<Profile> {
  if (!id) throw new Error("id is required");
  return api.get(id);
}
