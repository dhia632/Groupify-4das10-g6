package tn.esprit.gamification.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;

import java.util.List;

/** Appels synchrones vers le Course / Group Service, trouvé par son nom dans Eureka. */
@FeignClient(name = "course-group-service", fallbackFactory = GroupClientFallbackFactory.class)
public interface GroupClient {

    @GetMapping("/api/groups/{groupId}")
    GroupDTO getGroup(@PathVariable("groupId") Long groupId);

    @GetMapping("/api/groups/{groupId}/members")
    List<MemberDTO> getMembers(@PathVariable("groupId") Long groupId);

    @GetMapping("/api/projects/{projectId}")
    ProjectDTO getProject(@PathVariable("projectId") Long projectId);
}
