async function api(path, data) {
  const response = await fetch(path,data ? {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)
  } : {});
  const body = await response.json();
  if (!response.ok) throw Error(body.error);
  return body;
}

const backend = {
  analyze: input => api("/analyze", input),
  normalize: panel => api("/panel", panel),
  example: () => api("/example")
};
