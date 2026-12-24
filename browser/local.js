"use strict";

// A worker keeps the chart responsive during step refinement.
const backend = (() => {
  const source = document.getElementById("engine").textContent;
  const workerCode = source + `
    self.onmessage = ({data}) => {
      try {
        self.postMessage(MembCheck.analyze(data));
      } catch (error) {
        self.postMessage({error: error.message});
      }
    };`;

  function analyze(input) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(new Blob([workerCode], {type:"text/javascript"}));
      const worker = new Worker(url);
      URL.revokeObjectURL(url);
      worker.onmessage = ({data}) => {
        worker.terminate();
        if (data.error) reject(Error(data.error));
        else resolve(data);
      };
      worker.onerror = event => {
        worker.terminate();
        reject(Error(event.message || "The browser blocked the solver worker."));
      };
      worker.postMessage(input);
    });
  }

  return {
    analyze, measurements,
    normalize: Materials.normalize,
    example: () => Materials.normalize(pv20)
  };
})();
