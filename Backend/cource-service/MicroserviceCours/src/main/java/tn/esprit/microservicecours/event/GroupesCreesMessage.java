package tn.esprit.microservicecours.event;

import tn.esprit.microservicecours.dto.GroupeProposeDto;

import java.time.Instant;
import java.util.List;

/** Événement "groups.created" publié par ML Clustering sur "platform.events" (même enveloppe que PlatformEvent). */
public record GroupesCreesMessage(String eventId, String eventType, Instant occurredAt, Payload payload) {

    /** groupingRequestId = numéro de la demande côté Course ; vide si la demande vient d'ailleurs. */
    public record Payload(Long groupingRequestId, Long clusteringRequestId, Long courseId, List<Group> groups) {
        public List<GroupeProposeDto> versDto() {
            return groups.stream()
                    .map(g -> new GroupeProposeDto(g.defaultName(), g.gpaStdDev(), g.diversityIndex(),
                            g.memberIds().stream().map(Long::valueOf).toList()))
                    .toList();
        }
    }

    public record Group(String defaultName, List<String> memberIds, Double gpaStdDev, Double diversityIndex) {}
}
