package tn.esprit.microservicecours.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import tn.esprit.microservicecours.dto.ClusteringRequest;
import tn.esprit.microservicecours.dto.ClusteringResponse;

@FeignClient(name = "ml-clustering-service")
public interface MlClient {
    @PostMapping("/api/clustering")
    ClusteringResponse cluster(@RequestBody ClusteringRequest request);
}