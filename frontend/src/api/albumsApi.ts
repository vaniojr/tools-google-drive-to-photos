import { apiGet } from './client'

export type Album = {
  id: string
  googlePhotosAlbumId: string
  title: string
  sourceDriveFolderName: string | null
  mediaItemCount: number
  status: string
}

// Only albums this application created are ever returned — never the
// user's whole Google Photos library (09-google-api.md SS56).
export function listAlbums(): Promise<Album[]> {
  return apiGet<Album[]>('/api/albums')
}
