package tn.esprit.microservicecours.config;

import org.springframework.amqp.core.Binding;
import org.springframework.amqp.core.BindingBuilder;
import org.springframework.amqp.core.DirectExchange;
import org.springframework.amqp.core.FanoutExchange;
import org.springframework.amqp.core.Queue;
import org.springframework.amqp.core.QueueBuilder;
import org.springframework.amqp.core.TopicExchange;
import org.springframework.amqp.support.converter.JacksonJsonMessageConverter;
import org.springframework.amqp.support.converter.MessageConverter;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class RabbitMQConfig {
    public static final String EXCHANGE = "groupes.publies";
    public static final String PLATFORM_EXCHANGE = "platform.events";   // exchange commun de l'equipe

    @Bean
    public FanoutExchange groupesExchange() {
        return new FanoutExchange(EXCHANGE);
    }

    @Bean
    public TopicExchange platformExchange() {
        return new TopicExchange(PLATFORM_EXCHANGE);
    }

    // ---- "groups.created" publié par ML Clustering, avec la même DLQ que Gamification (exchange platform.events.dlx)
    public static final String GROUPS_CREATED = "groups.created";
    public static final String GROUPS_CREATED_QUEUE = "course-group.groups-created.queue";
    public static final String DEAD_LETTER_EXCHANGE = "platform.events.dlx";
    public static final String DEAD_LETTER_QUEUE = "course-group.dlq";

    @Bean
    public DirectExchange deadLetterExchange() {
        return new DirectExchange(DEAD_LETTER_EXCHANGE);
    }

    @Bean
    public Queue groupsCreatedQueue() {
        return QueueBuilder.durable(GROUPS_CREATED_QUEUE)
                .deadLetterExchange(DEAD_LETTER_EXCHANGE)
                .deadLetterRoutingKey(DEAD_LETTER_QUEUE)
                .build();
    }

    @Bean
    public Queue courseGroupDeadLetterQueue() {
        return QueueBuilder.durable(DEAD_LETTER_QUEUE).build();
    }

    @Bean
    public Binding groupsCreatedBinding(TopicExchange platformExchange, Queue groupsCreatedQueue) {
        return BindingBuilder.bind(groupsCreatedQueue).to(platformExchange).with(GROUPS_CREATED);
    }

    @Bean
    public Binding courseGroupDeadLetterBinding(DirectExchange deadLetterExchange, Queue courseGroupDeadLetterQueue) {
        return BindingBuilder.bind(courseGroupDeadLetterQueue).to(deadLetterExchange).with(DEAD_LETTER_QUEUE);
    }

    @Bean
    public MessageConverter jsonMessageConverter() {
        return new JacksonJsonMessageConverter();
    }
}
