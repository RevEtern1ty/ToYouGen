// Send local API requests, upload media and translate server errors.
export class ApiError extends Error {
  constructor(message, { code = "REQUEST_FAILED", status = 0, details = {} } = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export async function request(path, { method = "GET", body } = {}) {
  const options = {
    method,
    headers: { Accept: "application/json" },
  };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json; charset=utf-8";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch (error) {
    throw new ApiError("The local server is unavailable.", {
      code: "NETWORK_ERROR",
      details: { cause: String(error) },
    });
  }
  const contentType = response.headers.get("Content-Type") || "";
  let payload;
  try {
    payload = contentType.includes("application/json")
      ? await response.json()
      : { value: await response.text() };
  } catch (error) {
    throw new ApiError("The server returned a malformed response.", {
      code: "MALFORMED_RESPONSE",
      status: response.status,
      details: { cause: String(error) },
    });
  }
  if (!response.ok) {
    const apiError = payload?.error;
    throw new ApiError(
      apiError?.message || payload?.output || `Request failed (${response.status}).`,
      {
        code: apiError?.code || "REQUEST_FAILED",
        status: response.status,
        details: apiError?.details || {},
      },
    );
  }
  return payload;
}

export async function uploadAsset(topicId, { kind, sceneId, file }) {
  const query = new URLSearchParams({
    kind,
    filename: file.name,
  });
  if (sceneId) query.set("scene_id", sceneId);
  let response;
  try {
    response = await fetch(
      `/api/topics/${encodeURIComponent(topicId)}/assets/import?${query}`,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/octet-stream",
        },
        body: file,
      },
    );
  } catch (error) {
    throw new ApiError("The local server is unavailable.", {
      code: "NETWORK_ERROR",
      details: { cause: String(error) },
    });
  }
  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    throw new ApiError("The server returned a malformed upload response.", {
      code: "MALFORMED_RESPONSE",
      status: response.status,
    });
  }
  if (!response.ok) {
    throw new ApiError(payload?.error?.message || "Asset upload failed.", {
      code: payload?.error?.code || "UPLOAD_FAILED",
      status: response.status,
      details: payload?.error?.details || {},
    });
  }
  return payload;
}

export async function uploadSource(topicId, { file, title, trust }) {
  const query = new URLSearchParams({ filename: file.name });
  if (title) query.set("title", title);
  if (trust) query.set("trust", trust);
  let response;
  try {
    response = await fetch(
      `/api/topics/${encodeURIComponent(topicId)}/sources/import?${query}`,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/octet-stream",
        },
        body: file,
      },
    );
  } catch (error) {
    throw new ApiError("The local server is unavailable.", {
      code: "NETWORK_ERROR",
      details: { cause: String(error) },
    });
  }
  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    throw new ApiError("The server returned a malformed source response.", {
      code: "MALFORMED_RESPONSE",
      status: response.status,
    });
  }
  if (!response.ok) {
    throw new ApiError(payload?.error?.message || "Source upload failed.", {
      code: payload?.error?.code || "UPLOAD_FAILED",
      status: response.status,
      details: payload?.error?.details || {},
    });
  }
  return payload;
}

export async function uploadAudio(topicId, sceneId, file) {
  const query = new URLSearchParams({ filename: file.name });
  let response;
  try {
    response = await fetch(
      topicPath(topicId, `/audio/scenes/${encodeURIComponent(sceneId)}/replace`)
        + `?${query}`,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/octet-stream",
        },
        body: file,
      },
    );
  } catch (error) {
    throw new ApiError("The local server is unavailable.", {
      code: "NETWORK_ERROR",
      details: { cause: String(error) },
    });
  }
  let payload;
  try {
    payload = await response.json();
  } catch (error) {
    throw new ApiError("The server returned a malformed audio response.", {
      code: "MALFORMED_RESPONSE",
      status: response.status,
    });
  }
  if (!response.ok) {
    throw new ApiError(payload?.error?.message || "Audio upload failed.", {
      code: payload?.error?.code || "UPLOAD_FAILED",
      status: response.status,
      details: payload?.error?.details || {},
    });
  }
  return payload;
}

export async function uploadVisual(
  topicId,
  sceneId,
  slotKind,
  file,
  license = {},
) {
  const query = visualUploadQuery(file, license);
  return uploadBinary(
    topicPath(
      topicId,
      `/visuals/scenes/${encodeURIComponent(sceneId)}`
        + `/slots/${encodeURIComponent(slotKind)}/import`,
    ) + `?${query}`,
    file,
    "Visual upload failed.",
  );
}

export async function uploadThumbnail(
  topicId,
  file,
  { prompt = "", license = {} } = {},
) {
  const query = visualUploadQuery(file, license);
  if (prompt) query.set("prompt", prompt);
  return uploadBinary(
    topicPath(topicId, "/visuals/thumbnail/import") + `?${query}`,
    file,
    "Thumbnail upload failed.",
  );
}

function visualUploadQuery(file, license) {
  const query = new URLSearchParams({ filename: file.name });
  const fields = {
    license_name: license.licenseName,
    license_author: license.author,
    license_url: license.sourceUrl,
    license_notes: license.notes,
  };
  Object.entries(fields).forEach(([key, value]) => {
    if (value) query.set(key, value);
  });
  return query;
}

async function uploadBinary(path, file, fallbackMessage) {
  let response;
  try {
    response = await fetch(path, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/octet-stream",
      },
      body: file,
    });
  } catch (error) {
    throw new ApiError("The local server is unavailable.", {
      code: "NETWORK_ERROR",
      details: { cause: String(error) },
    });
  }
  let payload;
  try {
    payload = await response.json();
  } catch {
    throw new ApiError("The server returned a malformed upload response.", {
      code: "MALFORMED_RESPONSE",
      status: response.status,
    });
  }
  if (!response.ok) {
    throw new ApiError(payload?.error?.message || fallbackMessage, {
      code: payload?.error?.code || "UPLOAD_FAILED",
      status: response.status,
      details: payload?.error?.details || {},
    });
  }
  return payload;
}

export function topicPath(topicId, suffix = "") {
  return `/api/topics/${encodeURIComponent(topicId)}${suffix}`;
}
