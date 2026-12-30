package tn.esprit.gateway.config;

import org.springframework.cloud.loadbalancer.annotation.LoadBalancerClient;
import org.springframework.context.annotation.Configuration;

/** Répartition de charge aléatoire pour le profiling-service (supprimer les 2 fichiers de ce dossier pour revenir au tourniquet). */
@Configuration
@LoadBalancerClient(name = "profiling-service", configuration = ProfilingLoadBalancerConfig.class)
public class LoadBalancerConfiguration {
}
