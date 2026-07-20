import { apiGet } from './client'

export const DRIVE_ROOT = 'root'

export type DriveFolder = {
  id: string
  name: string
}

export type DriveFolderPage = {
  folders: DriveFolder[]
  nextPageToken: string | null
}

export function listDriveFolders(
  parentId: string,
  pageToken?: string | null,
): Promise<DriveFolderPage> {
  const params = new URLSearchParams({ parentId })
  if (pageToken) {
    params.set('pageToken', pageToken)
  }
  return apiGet<DriveFolderPage>(`/api/drive/folders?${params.toString()}`)
}

export function searchDriveFolders(
  query: string,
  pageToken?: string | null,
): Promise<DriveFolderPage> {
  const params = new URLSearchParams({ q: query })
  if (pageToken) {
    params.set('pageToken', pageToken)
  }
  return apiGet<DriveFolderPage>(`/api/drive/folders/search?${params.toString()}`)
}
